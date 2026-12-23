"""Traitements en tâche de fond : indexation d'un document, résumés, outils PDF."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import numpy as np

from . import chunking, llm, pdf_ops, pdf_text, summarize
from .config import settings
from .db import Database, new_id
from .jobs import JobQueue
from .retrieval import vectors


def doc_path(doc_id: str) -> Path:
    return settings.files_dir / f"{doc_id}.pdf"


def safe_stem(name: str) -> str:
    stem = Path(name).stem
    stem = re.sub(r"[^\w\- ]+", "", stem, flags=re.UNICODE).strip().replace(" ", "_")
    return (stem or "document")[:60]


# ---------- Indexation ----------

def ingest(db: Database, payload: dict, progress) -> dict:
    """Analyse un document ; en cas d'échec, le document passe en « erreur » et peut être relancé."""
    from .jobs import JobCancelled
    try:
        return _ingest(db, payload, progress)
    except JobCancelled:
        raise
    except Exception as e:
        if QUEUE is not None and QUEUE.stopping:
            raise                      # fermeture de DocVault : l'analyse reprendra au démarrage
        msg = str(e)
        if isinstance(e, llm.LlmUnavailable):
            msg = "Le moteur d'IA ne répondait pas pendant l'analyse. Relancez l'analyse (" + msg[:200] + ")."
        db.run("UPDATE documents SET status='erreur', message=? WHERE id=?", (msg[:500], payload["doc_id"]))
        raise


QUEUE = None   # file de tâches (définie par register_all)


def _alive(db: Database, doc_id: str) -> bool:
    return db.one("SELECT 1 AS x FROM documents WHERE id=?", (doc_id,)) is not None


def _size_priority(pages: int) -> int:
    """Petits documents d'abord : ils sont prêts en quelques secondes au lieu d'attendre les gros."""
    return 3 if pages <= 30 else 5 if pages <= 300 else 7


def _ingest(db: Database, payload: dict, progress) -> dict:
    """Étape 1 : texte, OCR et découpage. Le document devient interrogeable (recherche par mots-clés)
    et sa fiche peut être rédigée sans attendre l'index sémantique, construit en parallèle (étape 2)."""
    doc_id = payload["doc_id"]
    doc = db.one("SELECT * FROM documents WHERE id=?", (doc_id,))
    if not doc:
        return {"ignore": "document supprimé"}

    def step(p: float, msg: str) -> None:
        progress(p, msg)                       # lève JobCancelled si le document a été supprimé
        db.run("UPDATE documents SET status='indexation', progress=?, message=? WHERE id=?", (p, msg, doc_id))

    t0 = time.time()
    # 1. texte des pages (sauté si déjà fait : reprise)
    have = db.one("SELECT COUNT(*) AS n FROM pages WHERE doc_id=?", (doc_id,))["n"]
    if have != doc["pages"]:
        step(0.01, "Extraction du texte")
        texts = pdf_text.extract_pages(doc_path(doc_id), lambda i, n: step(
            0.01 + 0.07 * i / n, f"Extraction du texte {i}/{n}"))
        with db.tx() as c:
            c.execute("DELETE FROM pages WHERE doc_id=?", (doc_id,))
            c.executemany("INSERT INTO pages(doc_id, page_no, text) VALUES (?,?,?)",
                          [(doc_id, i, t) for i, t in enumerate(texts, start=1)])
    texts = [r["text"] for r in db.all("SELECT text FROM pages WHERE doc_id=? ORDER BY page_no", (doc_id,))]
    # 1 bis. OCR des pages sans couche texte (PDF scanné), si les modèles OCR sont installés
    from .tools import ocr
    empty = [i for i, t in enumerate(texts, start=1) if len(t) < 30]
    n_ocr = len(empty) if empty and ocr.available() else 0
    if empty and ocr.available():
        done = {r["page_no"] for r in db.all("SELECT page_no FROM pages WHERE doc_id=? AND text LIKE '[OCR]%'", (doc_id,))}
        for k, pno in enumerate(empty):
            if pno in done:
                continue
            step(0.08 + 0.3 * k / len(empty), f"Lecture des pages scannées (OCR) {k + 1}/{len(empty)}")
            pt = ocr.ocr_image(ocr.render(doc_path(doc_id), pno - 1))
            db.run("UPDATE pages SET text=? WHERE doc_id=? AND page_no=?",
                   ("[OCR] " + pt.text if pt.text else "[OCR]", doc_id, pno))
        texts = [r["text"].removeprefix("[OCR] ").removeprefix("[OCR]") for r in
                 db.all("SELECT text FROM pages WHERE doc_id=? ORDER BY page_no", (doc_id,))]
        with db.tx() as c:
            for i, t in enumerate(texts, start=1):
                c.execute("UPDATE pages SET text=? WHERE doc_id=? AND page_no=?", (t, doc_id, i))
    text_pages = sum(1 for t in texts if len(t) >= 30)
    db.run("UPDATE documents SET text_pages=? WHERE id=?", (text_pages, doc_id))
    if text_pages == 0:
        raise RuntimeError("Aucun texte détecté, même par reconnaissance de caractères. "
                           "Vérifiez que le document contient bien du texte lisible."
                           if ocr.available() else
                           "Aucun texte détecté : ce PDF semble scanné. Les modèles OCR ne sont pas installés : "
                           "relancez l'installation.")

    # 2. fragments (alimentent aussi l'index plein texte : interrogeable dès maintenant)
    n_chunks = db.one("SELECT COUNT(*) AS n FROM chunks WHERE doc_id=?", (doc_id,))["n"]
    if n_chunks == 0:
        step(0.39, "Découpage en fragments")
        chunks = chunking.chunk_pages(texts, settings.chunk_chars, settings.chunk_overlap)
        with db.tx() as c:
            c.executemany("INSERT INTO chunks(doc_id, page_no, seq, section, text) VALUES (?,?,?,?,?)",
                          [(doc_id, ch.page_no, ch.seq, ch.section, ch.text) for ch in chunks])
    db.run("UPDATE documents SET texte_pret=1 WHERE id=?", (doc_id,))
    step(0.4, "Texte prêt : indexation sémantique en file d'attente")

    # étapes suivantes, en parallèle : index sémantique et fiche
    prio = _size_priority(doc["pages"])
    if not QUEUE.pending("embed", doc_id):
        QUEUE.submit("embed", {"doc_id": doc_id, "ocr_pages": n_ocr}, priority=prio)
    if payload.get("fiche", True) and not db.one("SELECT 1 AS x FROM summaries WHERE doc_id=? AND kind='fiche'", (doc_id,)) \
            and not QUEUE.pending("summary", doc_id, '"fiche"'):
        QUEUE.submit("summary", {"doc_id": doc_id, "kind": "fiche", "auto": True}, priority=10 + prio)
    return {"pages_texte": text_pages, "duree_s": round(time.time() - t0, 1)}


def embed_doc(db: Database, payload: dict, progress) -> dict:
    try:
        return _embed_doc(db, payload, progress)
    except Exception as e:
        from .jobs import JobCancelled
        if not isinstance(e, JobCancelled) and not (QUEUE is not None and QUEUE.stopping):
            msg = str(e)
            if isinstance(e, llm.LlmUnavailable):
                msg = "Le moteur de recherche sémantique ne répondait pas. Relancez l'analyse (" + msg[:200] + ")."
            db.run("UPDATE documents SET status='erreur', message=? WHERE id=?", (msg[:500], payload["doc_id"]))
        raise


def _embed_doc(db: Database, payload: dict, progress) -> dict:
    """Étape 2 : vecteurs de recherche sémantique (seuls les fragments sans vecteur : reprise possible)."""
    doc_id = payload["doc_id"]
    doc = db.one("SELECT * FROM documents WHERE id=?", (doc_id,))
    if not doc:
        return {"ignore": "document supprimé"}
    t0 = time.time()
    todo = db.all("SELECT id, section, text FROM chunks WHERE doc_id=? AND embedding IS NULL ORDER BY id",
                  (doc_id,))
    total = db.one("SELECT COUNT(*) AS n FROM chunks WHERE doc_id=?", (doc_id,))["n"]
    done = total - len(todo)
    from .engine import embeddings_on_gpu
    # sur processeur, petits lots : une requête d'un gros document ne retarde pas longtemps celles
    # des autres documents indexés en même temps ; sur carte graphique, lots plus grands (plus rapide)
    gpu = embeddings_on_gpu()
    batch = 16 if gpu else 4
    t_start, start_done = time.time(), done
    for i in range(0, len(todo), batch):
        msg = f"Indexation sémantique {done}/{total}"
        if done - start_done >= 2 * batch:          # estimation du temps restant (gros documents)
            rest = (total - done) * (time.time() - t_start) / (done - start_done)
            if rest >= 90:
                msg += f" — environ {round(rest / 60)} min restantes"
        progress(0.4 + 0.6 * done / max(total, 1), msg)          # point d'annulation
        db.run("UPDATE documents SET status='indexation', progress=?, message=? WHERE id=?",
               (0.4 + 0.6 * done / max(total, 1), msg, doc_id))
        if not gpu:
            # une question est en cours de réponse : l'indexation (sur processeur) attend qu'elle finisse
            waited = 0.0
            while llm.ACTIVE_CHATS > 0 and waited < 180:
                progress(0.4 + 0.6 * done / max(total, 1), msg + " — en pause pendant une réponse")
                time.sleep(0.5)
                waited += 0.5
        part = todo[i:i + batch]
        inputs = [(f"{r['section']}\n{r['text']}" if r["section"] else r["text"]) for r in part]
        vecs = llm.embed(inputs, batch=batch)
        with db.tx() as c:
            c.executemany("UPDATE chunks SET embedding=? WHERE id=?",
                          [(v.astype(np.float32).tobytes(), r["id"]) for v, r in zip(vecs, part)])
        done += len(part)
    vectors.drop(doc_id)
    if not _alive(db, doc_id):
        return {"ignore": "document supprimé"}

    n_pages = doc["pages"]
    text_pages = doc["text_pages"] if doc["text_pages"] is not None else n_pages
    msg = None
    n_ocr = payload.get("ocr_pages", 0)
    if n_ocr:
        msg = f"{n_ocr} page(s) scannée(s) lue(s) par reconnaissance de caractères (OCR) : vérifiez les chiffres importants."
    if text_pages < n_pages:
        msg = (msg + " " if msg else "") + f"{n_pages - text_pages} page(s) sans texte lisible n'ont pas été analysées."
    db.run("UPDATE documents SET status='pret', indexed=1, progress=1, message=? WHERE id=?", (msg, doc_id))
    db.log("indexation", {"doc": doc_id, "fragments": total, "duree_s": round(time.time() - t0, 1)})
    return {"fragments": total, "duree_s": round(time.time() - t0, 1)}


def summary(db: Database, payload: dict, progress) -> dict:
    doc_id, kind = payload["doc_id"], payload["kind"]
    if not _alive(db, doc_id):
        return {"ignore": "document supprimé"}
    if not db.one("SELECT id FROM documents WHERE id=? AND (texte_pret=1 OR indexed=1)", (doc_id,)):
        raise RuntimeError("Le texte du document n'est pas encore extrait.")
    prio = payload.get("priority", 5)

    def checkpoint(p: float, msg: str) -> None:
        progress(p, msg)
        # entre deux lectures : une fiche longue cède sa place à une demande plus urgente
        # (petit document, résumé demandé par l'utilisateur) ; ses notes sont gardées
        if QUEUE is not None and QUEUE.more_urgent("resume", prio):
            from .jobs import JobYield
            raise JobYield()

    content = summarize.summarize(db, doc_id, kind, checkpoint)
    db.log("resume", {"doc": doc_id, "type": kind})
    return {"kind": kind, "length": len(content)}


# ---------- Outils PDF ----------

# Valeurs secrètes (mots de passe, certificats) : gardées en mémoire le temps du traitement, jamais
# écrites en base ni dans le journal. Après un redémarrage, l'opération doit être relancée.
SECRET_KEYS = {"password", "user_password", "owner_password", "p12_password"}
SECRETS: dict[str, dict] = {}

TOOLS = {
    # organiser (lot 1)
    "fusionner", "diviser", "extraire", "supprimer", "pivoter", "reorganiser",
    # optimiser, OCR, extraction
    "compresser", "ocr", "extraire_images", "extraire_texte", "tableaux_excel", "tableaux_csv",
    # conversions depuis PDF
    "pdf_word", "pdf_excel", "pdf_powerpoint", "pdf_images",
    # conversions vers PDF (fichiers déposés, pas de document de la bibliothèque)
    "office_pdf", "images_pdf",
    # sécurité
    "proteger", "permissions", "deverrouiller", "metadonnees", "effacer_metadonnees", "filigrane",
    "signature_visuelle", "signature_electronique",
    # édition
    "editer",
}
NO_DOC_TOOLS = {"office_pdf", "images_pdf"}


def public_params(params: dict) -> dict:
    """Paramètres affichables dans l'historique : secrets masqués, images (lourdes) résumées."""
    out = {}
    for k, v in params.items():
        if k in SECRET_KEYS:
            out[k] = "••••"
        elif k == "elements" and isinstance(v, list):
            out[k] = f"{len(v)} élément(s)"
        elif isinstance(v, str) and v.startswith("data:"):
            out[k] = "(image)"
        else:
            out[k] = v
    return out


def _run(tool: str, srcs: list[Path], p: dict, secret: dict, out_dir: Path, stem: str, title: str,
         progress) -> tuple[Path, dict]:
    from .tools import compress as tc, convert as tv, edit as te, ocr as to, protect as tp

    src = srcs[0] if srcs else None
    o = lambda suffix: out_dir / f"{stem}{suffix}"  # noqa: E731
    info: dict = {}
    if tool == "fusionner":
        return pdf_ops.merge(srcs, o("_fusion.pdf")), info
    if tool == "diviser":
        every = int(p["every"]) if p.get("every") else None
        return pdf_ops.split(src, out_dir, every=every, ranges=p.get("ranges"), stem=stem), info
    if tool == "extraire":
        return pdf_ops.extract(src, p.get("pages", ""), o("_extrait.pdf")), info
    if tool == "supprimer":
        return pdf_ops.delete(src, p.get("pages", ""), o("_modifie.pdf")), info
    if tool == "pivoter":
        return pdf_ops.rotate(src, p.get("pages", ""), int(p.get("angle", 90)), o("_pivote.pdf")), info
    if tool == "reorganiser":
        return pdf_ops.reorder(src, [int(x) for x in p.get("order", [])], o("_reorganise.pdf")), info
    if tool == "compresser":
        info = tc.compress(src, o("_compresse.pdf"), p.get("level", "recommandee"), progress)
        return o("_compresse.pdf"), info
    if tool == "ocr":
        info = to.make_searchable(src, o("_ocr.pdf"), only_without_text=not p.get("all_pages"), progress=progress)
        return o("_ocr.pdf"), info
    if tool == "extraire_images":
        return tv.extract_embedded_images(src, out_dir, stem), info
    if tool == "extraire_texte":
        return tv.pdf_to_text(src, o(".txt")), info
    if tool in ("tableaux_excel", "pdf_excel"):
        info = tv.pdf_to_xlsx(src, o(".xlsx"), progress)
        return o(".xlsx"), info
    if tool == "tableaux_csv":
        f, n = tv.pdf_to_csv(src, out_dir, stem, progress)
        return f, {"tableaux": n}
    if tool == "pdf_word":
        info = tv.pdf_to_docx(src, o(".docx"), progress)
        return o(".docx"), info
    if tool == "pdf_powerpoint":
        info = tv.pdf_to_pptx(src, o(".pptx"), progress)
        return o(".pptx"), info
    if tool == "pdf_images":
        return tv.pdf_to_images(src, out_dir, p.get("format", "png"), int(p.get("dpi", 150)), p.get("pages", ""), stem), info
    if tool == "office_pdf":
        outs = []
        for i, f in enumerate(srcs, start=1):
            progress(i / (len(srcs) + 1), f"Conversion de {f.name}")
            original = f.name.split("_", 1)[-1]          # retire le préfixe d'ordre « 001_ »
            outs.append(tv.office_to_pdf(f, out_dir / f"{safe_stem(original)}.pdf"))
        if len(outs) == 1:
            return outs[0], {"fichiers": 1}
        if p.get("merge"):
            return pdf_ops.merge(outs, o("_fusion.pdf")), {"fichiers": len(outs)}
        z = out_dir / f"{stem}_pdf.zip"
        import zipfile
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in outs:
                zf.write(f, f.name)
        return z, {"fichiers": len(outs)}
    if tool == "images_pdf":
        return tv.images_to_pdf(srcs, o(".pdf"), p.get("page_format", "a4"), float(p.get("margin_mm", 10))), info
    if tool == "proteger":
        info = tp.protect(src, o("_protege.pdf"), secret.get("user_password", ""), secret.get("owner_password", ""),
                          allow_print=bool(p.get("allow_print", True)), allow_copy=bool(p.get("allow_copy")),
                          allow_modify=bool(p.get("allow_modify")), allow_annotate=bool(p.get("allow_annotate")))
        return o("_protege.pdf"), info
    if tool == "permissions":
        info = tp.restrict(src, o("_restreint.pdf"), secret.get("owner_password", ""),
                           allow_print=bool(p.get("allow_print", True)), allow_copy=bool(p.get("allow_copy")),
                           allow_modify=bool(p.get("allow_modify")), allow_annotate=bool(p.get("allow_annotate")))
        return o("_restreint.pdf"), info
    if tool == "deverrouiller":
        info = tp.unlock(src, o("_deverrouille.pdf"), secret.get("password", ""))
        return o("_deverrouille.pdf"), info
    if tool == "metadonnees":
        info = tp.set_metadata(src, o(".pdf"), p.get("fields", {}))
        return o(".pdf"), info
    if tool == "effacer_metadonnees":
        info = tp.strip_metadata(src, o("_anonyme.pdf"))
        return o("_anonyme.pdf"), info
    if tool == "filigrane":
        info = tp.watermark(src, o("_filigrane.pdf"), p.get("text", ""), opacity=float(p.get("opacity", 0.18)),
                            size=int(p.get("size", 60)), angle=int(p.get("angle", 45)),
                            hexcolor=p.get("color", "#c8102e"), pages=p.get("pages", ""),
                            mosaic=bool(p.get("mosaic")), under=bool(p.get("under")))
        return o("_filigrane.pdf"), info
    if tool == "signature_visuelle":
        info = tp.visual_signature(src, o("_signe.pdf"), p.get("image", ""), page=p.get("page", "derniere"),
                                   position=p.get("position", "bas-droite"), width=float(p.get("width", 0.3)),
                                   label=p.get("label", ""))
        return o("_signe.pdf"), info
    if tool == "signature_electronique":
        if "p12" not in secret:
            raise pdf_ops.PdfOpError("Opération interrompue : relancez-la (le certificat n'est jamais conservé).")
        info = tp.digital_signature(src, o("_signe.pdf"), secret["p12"], secret.get("p12_password", ""),
                                    reason=p.get("reason", ""), location=p.get("location", ""),
                                    signer_name=p.get("name", ""))
        return o("_signe.pdf"), info
    if tool == "editer":
        info = te.apply(src, o("_modifie.pdf"), elements=p.get("elements") or [],
                        page_numbers=p.get("page_numbers"), header_footer=p.get("header_footer"),
                        crop=p.get("crop"), title=title)
        return o("_modifie.pdf"), info
    raise pdf_ops.PdfOpError(f"Outil inconnu : {tool}")


def pdf_tool(db: Database, payload: dict, progress) -> dict:
    op_id = payload["op_id"]
    tool = payload["tool"]
    ids: list[str] = payload.get("doc_ids", [])
    p = payload.get("params", {})
    secret = SECRETS.pop(op_id, {})
    if payload.get("has_secret") and not secret:
        raise pdf_ops.PdfOpError("Opération interrompue : relancez-la (les mots de passe ne sont jamais conservés).")
    t0 = time.time()
    out_dir = settings.outputs_dir / op_id
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        if tool in NO_DOC_TOOLS:
            in_dir = out_dir / "entrees"
            srcs = sorted(in_dir.iterdir(), key=lambda f: f.name) if in_dir.exists() else []
            if not srcs:
                raise pdf_ops.PdfOpError("Aucun fichier à convertir.")
            stem, title = safe_stem(srcs[0].name.split("_", 1)[-1]), ""
            srcs = [f for f in srcs]
        else:
            names = {d["id"]: d["name"] for d in db.all(
                f"SELECT id, name FROM documents WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))} if ids else {}
            if not ids or any(i not in names for i in ids):
                raise pdf_ops.PdfOpError("Un document sélectionné n'existe plus.")
            srcs = [doc_path(i) for i in ids]
            stem, title = safe_stem(names[ids[0]]), Path(names[ids[0]]).stem
        progress(0.05, "Traitement")
        out, info = _run(tool, srcs, p, secret, out_dir, stem, title, progress)
    except pdf_ops.PdfOpError as e:
        db.run("UPDATE operations SET status='erreur', message=?, duration_ms=? WHERE id=?",
               (str(e), int((time.time() - t0) * 1000), op_id))
        raise
    except Exception as e:  # noqa: BLE001 - message lisible pour l'utilisateur, détail dans le journal
        db.run("UPDATE operations SET status='erreur', message=?, duration_ms=? WHERE id=?",
               (f"Échec du traitement : {str(e)[:300]}", int((time.time() - t0) * 1000), op_id))
        raise
    finally:
        secret.clear()
    ms = int((time.time() - t0) * 1000)
    db.run("UPDATE operations SET status='termine', output_name=?, output_path=?, duration_ms=?, message=? WHERE id=?",
           (out.name, str(out), ms, json.dumps(info, ensure_ascii=False) if info else None, op_id))
    db.log("outil_pdf", {"outil": tool, "documents": ids, "resultat": out.name})
    return {"op_id": op_id, "output_name": out.name, "duration_ms": ms, "info": info}


def register_all(db: Database, queue: JobQueue) -> None:
    global QUEUE
    QUEUE = queue
    queue.register("ingest", "extraction", lambda p, pr: ingest(db, p, pr))
    queue.register("embed", "indexation", lambda p, pr: embed_doc(db, p, pr))
    queue.register("summary", "resume", lambda p, pr: summary(db, p, pr))
    queue.register("pdf_tool", "pdf", lambda p, pr: pdf_tool(db, p, pr))


def create_operation(db: Database, queue: JobQueue, tool: str, doc_ids: list[str], params: dict,
                     secret: dict | None = None, files: list[tuple[str, bytes]] | None = None) -> dict:
    if tool not in TOOLS:
        raise pdf_ops.PdfOpError(f"Outil inconnu : {tool}")
    if tool in NO_DOC_TOOLS:
        if not files:
            raise pdf_ops.PdfOpError("Déposez au moins un fichier.")
    elif not doc_ids:
        raise pdf_ops.PdfOpError("Sélectionnez un document.")
    # les valeurs secrètes ne passent jamais par la base
    secret = dict(secret or {})
    for k in list(params):
        if k in SECRET_KEYS:
            secret[k] = params.pop(k)
    op_id = new_id()
    if files:
        in_dir = settings.outputs_dir / op_id / "entrees"
        in_dir.mkdir(parents=True, exist_ok=True)
        for i, (name, data) in enumerate(files, start=1):
            (in_dir / f"{i:03d}_{Path(name).name}").write_bytes(data)
    if secret:
        SECRETS[op_id] = secret
    shown = public_params(params)
    for k in secret:
        if k in SECRET_KEYS:
            shown[k] = "••••"            # on montre qu'un mot de passe a été saisi, jamais sa valeur
    if files:
        shown["fichiers"] = [Path(n).name for n, _ in files]
    db.run("INSERT INTO operations(id, tool, inputs, status, created_at) VALUES (?,?,?, 'en_cours', ?)",
           (op_id, tool, json.dumps({"doc_ids": doc_ids, "params": shown}, ensure_ascii=False), time.time()))
    jid = queue.submit("pdf_tool", {"op_id": op_id, "tool": tool, "doc_ids": doc_ids, "params": params,
                                    "has_secret": bool(secret)})
    return {"op_id": op_id, "job_id": jid}
