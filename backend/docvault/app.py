"""API web de DocVault (FastAPI) et service de l'interface."""
from __future__ import annotations

import json
import logging
import os
import shutil
import sys
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import (FileResponse, JSONResponse, PlainTextResponse, RedirectResponse,
                               Response, StreamingResponse)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import (__version__, catalog, langues, llm, model_service, pdf_ops, pdf_text, providers, rag, retrieval,
               services, summarize)
from .engine import engine
from .config import ROOT, settings
from .db import Database, new_id
from .jobs import JobQueue

log = logging.getLogger("docvault")

COOKIE = "docvault_session"
FRONTEND = ROOT / "frontend" / "dist"


class SummaryReq(BaseModel):
    kind: str
    force: bool = False


class AskReq(BaseModel):
    question: str
    langue: str | None = None   # langue de l'interface : celle de la réponse si le modèle la maîtrise
    mode: str | None = None     # « resume » : bouton « Résume-moi… » de l'interface, quelle que soit la langue


class RegenReq(BaseModel):
    langue: str | None = None


class MultiConvReq(BaseModel):
    doc_ids: list[str]
    title: str = ""


class ConvDocsReq(BaseModel):
    doc_ids: list[str]


class ToolReq(BaseModel):
    doc_ids: list[str]
    params: dict = {}


class ActiveReq(BaseModel):
    provider: str
    model: str


class DownloadReq(BaseModel):
    provider: str = "integre"
    catalogue: str | None = None
    model: str | None = None


class ProviderReq(BaseModel):
    nom: str = ""
    url: str


def create_app(start_workers: bool = True) -> FastAPI:
    db = Database(settings.db_path)
    queue = JobQueue(db)
    services.register_all(db, queue)
    model_service.register(db, queue)
    model_service.warm_up(db)
    secret = settings.secret()
    if providers.CURRENT["provider"] is None:
        # application lancée sans le lanceur (tests, serveur externe) : modèle actif sans démarrer de moteur
        act = providers.get_active(db)
        try:
            providers.set_current(providers.get(db, act["provider"]), act["model"])
        except KeyError:
            providers.set_current(providers.get(db, "integre"), act["model"])

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if start_workers:
            queue.start()
        yield
        queue.stop()

    app = FastAPI(title="DocVault", version=__version__, docs_url="/api/docs", openapi_url="/api/openapi.json",
                  lifespan=lifespan)
    app.state.db = db
    app.state.queue = queue

    # ---------- Sécurité : poste local uniquement ----------
    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = (request.headers.get("host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost", "testserver"):
            # bloque les attaques de type « DNS rebinding » depuis une page web malveillante
            return PlainTextResponse("Accès refusé : DocVault n'est accessible que depuis ce poste.", 403)
        path = request.url.path
        if path.startswith("/api/") and path not in ("/api/session",):
            if request.cookies.get(COOKIE) != secret:
                return JSONResponse({"detail": "Session absente. Ouvrez le lien affiché au démarrage de DocVault."},
                                    401)
            if request.method in ("POST", "PUT", "PATCH", "DELETE"):
                origin = request.headers.get("origin")
                if origin and origin.split("//")[-1].split(":")[0] not in ("127.0.0.1", "localhost"):
                    return JSONResponse({"detail": "Origine refusée."}, 403)
        resp: Response = await call_next(request)
        if path.startswith("/api/") and "cache-control" not in resp.headers:
            resp.headers["Cache-Control"] = "no-store"     # données toujours à jour (listes, états)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        return resp

    @app.get("/auth")
    def auth(t: str = ""):
        if t != secret:
            return PlainTextResponse("Lien invalide. Utilisez le lien affiché au démarrage de DocVault.", 403)
        r = RedirectResponse("/", 303)
        r.set_cookie(COOKIE, secret, httponly=True, samesite="strict", max_age=3600 * 24 * 90)
        return r

    @app.get("/api/session")
    def session(request: Request):
        return {"authenticated": request.cookies.get(COOKIE) == secret}

    # ---------- Documents ----------
    def doc_or_404(doc_id: str) -> dict:
        d = db.one("SELECT * FROM documents WHERE id=?", (doc_id,))
        if not d:
            raise HTTPException(404, "Document introuvable.")
        return d

    @app.post("/api/documents")
    async def upload(files: list[UploadFile] = File(...), analyze: bool = Form(True)):
        results = []
        limit = settings.max_upload_mb * 1024 * 1024
        # place pour le fichier, son index et les images de pages : refus clair plutôt qu'un disque plein
        free = shutil.disk_usage(settings.data_dir).free
        if free < 2 * 1024 ** 3:
            raise HTTPException(507, f"Espace disque insuffisant : il reste {free / 1024 ** 3:.1f} Go. "
                                     "Libérez de la place (au moins 2 Go) avant d'importer.")
        for f in files:
            name = Path(f.filename or "document.pdf").name[:200]
            fd, tmp_name = tempfile.mkstemp(suffix=".upload", dir=settings.files_dir)
            os.close(fd)        # sous Windows, un fichier resté ouvert ne peut être ni renommé ni supprimé
            tmp = Path(tmp_name)
            try:
                size = 0
                with open(tmp, "wb") as out:
                    while chunk := await f.read(1 << 20):
                        size += len(chunk)
                        if size > limit:
                            raise pdf_text.InvalidPdf(f"Fichier trop volumineux (limite {settings.max_upload_mb} Mo).")
                        out.write(chunk)
                if not name.lower().endswith(".pdf"):
                    raise pdf_text.InvalidPdf("Seuls les fichiers PDF sont acceptés pour l'instant.")
                protected = False
                try:
                    pages = pdf_text.validate(tmp, settings.max_pages)
                except pdf_text.InvalidPdf as e:
                    if "mot de passe" not in str(e):
                        raise
                    pages, protected = 0, True       # importé pour pouvoir être déverrouillé
                digest = pdf_text.sha256(tmp)
                existing = db.one("SELECT id, indexed FROM documents WHERE sha256=?", (digest,))
                if existing:
                    tmp.unlink(missing_ok=True)
                    if analyze and not existing["indexed"]:
                        _analyze(existing["id"])
                    results.append({"name": name, "id": existing["id"], "doublon": True})
                    continue
                doc_id = new_id()
                tmp.replace(services.doc_path(doc_id))
                db.run("INSERT INTO documents(id, name, sha256, size, pages, status, message, created_at) "
                       "VALUES (?,?,?,?,?, 'fichier', ?, ?)",
                       (doc_id, name, digest, size, pages,
                        "Protégé par mot de passe : déverrouillez-le avec Outils PDF > Déverrouiller." if protected else None,
                        time.time()))
                db.log("import", {"doc": doc_id, "nom": name, "pages": pages})
                if analyze and not protected:
                    _analyze(doc_id)
                results.append({"name": name, "id": doc_id, "pages": pages})
            except pdf_text.InvalidPdf as e:
                tmp.unlink(missing_ok=True)
                results.append({"name": name, "error": str(e)})
        return {"results": results}

    def _analyze(doc_id: str) -> str:
        """Lance l'analyse : extraction, puis index sémantique et fiche en parallèle (voir services)."""
        d = db.one("SELECT pages FROM documents WHERE id=?", (doc_id,))
        db.run("UPDATE documents SET status='en_attente', progress=0, message=NULL WHERE id=?", (doc_id,))
        return queue.submit("ingest", {"doc_id": doc_id}, priority=services._size_priority(d["pages"] if d else 0))

    @app.get("/api/documents")
    def list_docs():
        return db.all("SELECT d.*, (SELECT COUNT(*) FROM conversations c WHERE c.doc_id=d.id) AS conversations "
                      "FROM documents d ORDER BY created_at DESC")

    @app.get("/api/documents/{doc_id}")
    def get_doc(doc_id: str):
        return doc_or_404(doc_id)

    @app.post("/api/documents/{doc_id}/analyze")
    def analyze(doc_id: str):
        d = doc_or_404(doc_id)
        if d["status"] in ("en_attente", "indexation"):
            return {"detail": "Analyse déjà en cours."}
        if d["pages"] == 0:
            raise HTTPException(409, "Ce PDF est protégé par un mot de passe : déverrouillez-le d'abord.")
        return {"job_id": _analyze(doc_id)}

    @app.delete("/api/documents/{doc_id}")
    def delete_doc(doc_id: str):
        d = doc_or_404(doc_id)
        # arrête les traitements de ce document : les autres documents en attente reprennent aussitôt
        queue.cancel_doc(doc_id)
        with db.tx() as c:
            c.execute("DELETE FROM documents WHERE id=?", (doc_id,))
            # conversations multi-documents qui n'ont plus aucun document : supprimées ; les autres restent
            c.execute("DELETE FROM conversations WHERE doc_id IS NULL AND id NOT IN "
                      "(SELECT DISTINCT conversation_id FROM conversation_docs)")   # cascade : pages, fragments, résumés, conversations
        services.doc_path(doc_id).unlink(missing_ok=True)
        shutil.rmtree(settings.cache_dir / doc_id, ignore_errors=True)
        retrieval.vectors.drop(doc_id)
        db.log("suppression", {"doc": doc_id, "nom": d["name"]})
        return {"deleted": doc_id}

    @app.get("/api/documents/{doc_id}/file")
    def download_doc(doc_id: str):
        d = doc_or_404(doc_id)
        return FileResponse(services.doc_path(doc_id), media_type="application/pdf", filename=d["name"])

    @app.get("/api/documents/{doc_id}/pages/{page_no}.png")
    def page_image(doc_id: str, page_no: int, w: int = 900):
        d = doc_or_404(doc_id)
        if page_no < 1 or page_no > d["pages"]:
            raise HTTPException(404, "Page inexistante.")
        width = 220 if w <= 220 else (900 if w <= 900 else 1400)
        out = pdf_text.render_page(services.doc_path(doc_id), page_no, width,
                                   settings.cache_dir / doc_id / f"{page_no}_{width}.png")
        return FileResponse(out, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})

    @app.get("/api/documents/{doc_id}/pages/{page_no}/text")
    def page_text(doc_id: str, page_no: int):
        r = db.one("SELECT text FROM pages WHERE doc_id=? AND page_no=?", (doc_id, page_no))
        if not r:
            raise HTTPException(404, "Texte non disponible (document non analysé).")
        return r

    # ---------- Résumés ----------
    @app.get("/api/summary-kinds")
    def summary_kinds():
        return [{"kind": k, "label": v["label"]} for k, v in summarize.KINDS.items()]

    @app.get("/api/documents/{doc_id}/summaries")
    def get_summaries(doc_id: str):
        doc_or_404(doc_id)
        done = {r["kind"]: r for r in db.all("SELECT * FROM summaries WHERE doc_id=?", (doc_id,))}
        pending = {}
        for j in db.all("SELECT id, payload, status, progress, message FROM jobs WHERE kind='summary' "
                        "AND status IN ('en_attente','en_cours','erreur') ORDER BY created_at", ()):
            p = json.loads(j["payload"])
            if p.get("doc_id") == doc_id:
                pending[p["kind"]] = {k: j[k] for k in ("id", "status", "progress", "message")}
        out = []
        for k, v in summarize.KINDS.items():
            item = {"kind": k, "label": v["label"], "summary": done.get(k)}
            job = pending.get(k)
            if job and not (job["status"] == "erreur" and done.get(k)):
                item["job"] = job
            out.append(item)
        return out

    @app.post("/api/documents/{doc_id}/summaries")
    def make_summary(doc_id: str, req: SummaryReq):
        d = doc_or_404(doc_id)
        if req.kind not in summarize.KINDS:
            raise HTTPException(400, "Type de résumé inconnu.")
        if not d["indexed"] and d["status"] not in ("en_attente", "indexation"):
            raise HTTPException(409, "Analysez d'abord le document.")
        if not d["indexed"] and not d["texte_pret"]:
            raise HTTPException(409, "Le texte du document est en cours d'extraction : réessayez dans un instant.")
        if req.force:
            db.run("DELETE FROM summaries WHERE doc_id=? AND kind=?", (doc_id, req.kind))
        elif db.one("SELECT 1 AS x FROM summaries WHERE doc_id=? AND kind=?", (doc_id, req.kind)):
            return {"detail": "Déjà disponible."}
        db.run("DELETE FROM jobs WHERE kind='summary' AND status='erreur' AND payload LIKE ?",
               (f'%"{doc_id}"%"{req.kind}"%',))
        if (j := queue.pending("summary", doc_id, f'"{req.kind}"')):
            # résumé automatique déjà en file : la demande de l'utilisateur le fait passer devant
            db.run("UPDATE jobs SET priority=1 WHERE id=? AND status='en_attente'", (j["id"],))
            return {"job_id": j["id"]}
        return {"job_id": queue.submit("summary", {"doc_id": doc_id, "kind": req.kind}, priority=1)}

    # ---------- Conversations ----------
    @app.get("/api/documents/{doc_id}/conversations")
    def list_convs(doc_id: str):
        doc_or_404(doc_id)
        return db.all("SELECT * FROM conversations WHERE doc_id=? ORDER BY updated_at DESC", (doc_id,))

    @app.post("/api/documents/{doc_id}/conversations")
    def new_conv(doc_id: str):
        doc_or_404(doc_id)
        cid, now = new_id(), time.time()
        db.run("INSERT INTO conversations(id, doc_id, title, created_at, updated_at) VALUES (?,?,?,?,?)",
               (cid, doc_id, "Nouvelle conversation", now, now))
        return db.one("SELECT * FROM conversations WHERE id=?", (cid,))

    MAX_MULTI_DOCS = 20

    def conv_docs(cid: str) -> list[dict]:
        """Documents d'une conversation multi-documents, avec leur étiquette stable (D1, D2…)."""
        rows = db.all("SELECT cd.position, d.id, d.name, d.pages, d.status, d.indexed, d.texte_pret, d.progress "
                      "FROM conversation_docs cd JOIN documents d ON d.id = cd.doc_id "
                      "WHERE cd.conversation_id=? ORDER BY cd.position", (cid,))
        for r in rows:
            r["label"] = f"D{r['position']}"
        return rows

    def conv_or_404(cid: str) -> dict:
        c = db.one("SELECT * FROM conversations WHERE id=?", (cid,))
        if not c:
            raise HTTPException(404, "Conversation introuvable.")
        c["multi"] = c["doc_id"] is None
        if c["multi"]:
            c["documents"] = conv_docs(cid)
        return c

    def _check_docs(doc_ids: list[str]) -> list[str]:
        ids = list(dict.fromkeys(doc_ids))          # sans doublon, ordre conservé
        if not ids:
            raise HTTPException(400, "Choisissez au moins un document.")
        if len(ids) > MAX_MULTI_DOCS:
            raise HTTPException(400, f"{MAX_MULTI_DOCS} documents au plus par conversation.")
        found = {r["id"] for r in db.all(f"SELECT id FROM documents WHERE id IN ({','.join('?' * len(ids))})", tuple(ids))}
        missing = [d for d in ids if d not in found]
        if missing:
            raise HTTPException(404, "Document introuvable.")
        return ids

    @app.get("/api/conversations")
    def list_multi_convs():
        """Conversations sur plusieurs documents (page Assistant), les plus récentes d'abord."""
        convs = db.all("SELECT * FROM conversations WHERE doc_id IS NULL ORDER BY updated_at DESC")
        for c in convs:
            c["multi"] = True
            c["documents"] = conv_docs(c["id"])
        return convs

    @app.post("/api/conversations")
    def new_multi_conv(req: MultiConvReq):
        ids = _check_docs(req.doc_ids)
        cid, now = new_id(), time.time()
        with db.tx() as c:
            c.execute("INSERT INTO conversations(id, doc_id, title, created_at, updated_at) VALUES (?,NULL,?,?,?)",
                      (cid, (req.title.strip() or "Nouvelle conversation")[:120], now, now))
            c.executemany("INSERT INTO conversation_docs(conversation_id, doc_id, position) VALUES (?,?,?)",
                          [(cid, d, i) for i, d in enumerate(ids, start=1)])
        return conv_or_404(cid)

    @app.put("/api/conversations/{cid}/documents")
    def set_conv_docs(cid: str, req: ConvDocsReq):
        """Ajoute ou retire des documents. Les étiquettes déjà attribuées ne changent pas : les citations
        des réponses précédentes restent justes."""
        c = conv_or_404(cid)
        if not c["multi"]:
            raise HTTPException(400, "Cette conversation porte sur un seul document.")
        ids = _check_docs(req.doc_ids)
        current = {r["doc_id"]: r["position"] for r in
                   db.all("SELECT doc_id, position FROM conversation_docs WHERE conversation_id=?", (cid,))}
        used = db.one("SELECT COALESCE(MAX(position), 0) AS m FROM conversation_docs WHERE conversation_id=?", (cid,))["m"]
        removed = [d for d in current if d not in ids]
        added = [d for d in ids if d not in current]
        with db.tx() as cx:
            for d in removed:
                cx.execute("DELETE FROM conversation_docs WHERE conversation_id=? AND doc_id=?", (cid, d))
            for i, d in enumerate(added, start=1):
                cx.execute("INSERT INTO conversation_docs(conversation_id, doc_id, position) VALUES (?,?,?)",
                           (cid, d, used + i))
        return conv_or_404(cid)

    def messages_of(cid: str) -> list[dict]:
        msgs = db.all("SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at", (cid,))
        for m in msgs:
            m["meta"] = json.loads(m["meta"]) if m["meta"] else None
        return msgs

    @app.get("/api/conversations/{cid}")
    def get_conv(cid: str):
        c = conv_or_404(cid)
        c["messages"] = messages_of(cid)
        return c

    @app.delete("/api/conversations/{cid}")
    def del_conv(cid: str):
        conv_or_404(cid)
        db.run("DELETE FROM conversations WHERE id=?", (cid,))
        return {"deleted": cid}

    def sse(event: str, data) -> str:
        return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    def _detached(events):
        """La réponse est calculée et enregistrée même si la page est fermée en cours de route :
        la question ne reste jamais sans réponse dans l'historique."""
        import queue as _queue
        import threading as _threading
        q: _queue.Queue = _queue.Queue()
        end = object()

        def run() -> None:
            try:
                for ev in events:
                    q.put(ev)
            except Exception as e:  # noqa: BLE001
                log.error("Réponse interrompue : %s", e)
            finally:
                q.put(end)

        _threading.Thread(target=run, name="reponse", daemon=True).start()

        def relay():
            while (item := q.get()) is not end:
                yield item
        return relay()

    def answer_stream(conv: dict, question: str, langue: str | None = None, mode: str | None = None):
        llm.chat_started()
        try:
            yield from _answer_stream(conv, question, langue, mode)
        finally:
            llm.chat_finished()

    def _answer_stream(conv: dict, question: str, langue: str | None = None, mode: str | None = None):
        lang = langues.answer_lang(langue)
        if conv["doc_id"] is None:
            yield from _answer_multi(conv, question, langue, mode)
            return
        t0 = time.time()
        doc = db.one("SELECT * FROM documents WHERE id=?", (conv["doc_id"],))
        # les messages vides (réponse interrompue) sont exclus : certains modèles les refusent dans l'historique
        history = [{"role": m["role"], "content": m["content"]} for m in messages_of(conv["id"]) if m["content"].strip()]
        if history and history[-1]["role"] == "user":
            history = history[:-1]
        meta: dict = {"sources": [], "flags": [], "langue": lang}
        if langue and langue != lang:
            meta["langue_demandee"] = langue           # l'IA ne rédige pas assez bien dans cette langue
        text = ""
        try:
            if not doc or not (doc["indexed"] or doc["texte_pret"]):
                text = ("Le texte de ce document est en cours d'extraction : posez votre question dans un instant."
                        if doc and doc["status"] in ("en_attente", "indexation")
                        else "Ce document n'est pas encore analysé. Lancez l'analyse ou attendez sa fin.")
                yield sse("token", {"t": text})
            elif mode == "resume" or rag.wants_full_summary(question):
                s = (db.one("SELECT content FROM summaries WHERE doc_id=? AND kind='detaille'", (doc["id"],))
                     or db.one("SELECT content FROM summaries WHERE doc_id=? AND kind='court'", (doc["id"],))
                     or db.one("SELECT content FROM summaries WHERE doc_id=? AND kind='fiche'", (doc["id"],)))
                if s:
                    text = "Voici le résumé de l'ensemble du document :\n\n" + s["content"]
                    meta["mode"] = "resume"
                    meta["langue"] = "fr"                    # les résumés sont rédigés en français
                else:
                    if not queue.pending("summary", doc["id"], '"court"'):
                        queue.submit("summary", {"doc_id": doc["id"], "kind": "court"}, priority=1)
                    text = ("Un résumé fiable du document entier demande de lire toutes ses pages. "
                            "Je le prépare : il apparaîtra dans l'onglet Résumés dans quelques instants.")
                    meta["mode"] = "resume_en_cours"
                yield sse("token", {"t": text})
            else:
                query = question
                last_user = next((m["content"] for m in reversed(history) if m["role"] == "user"), None)
                if last_user and len(question.split()) < 7:
                    query = f"{last_user}\n{question}"      # question de relance courte : garde le contexte
                # petit contexte (serveur externe à 4 096 jetons) : moins d'extraits pour ne pas déborder
                k = settings.top_k if providers.CURRENT["context"] >= 8000 else min(settings.top_k, 4)
                hits = retrieval.search(db, doc["id"], query, k=k)
                if not doc["indexed"]:
                    # index sémantique en construction : recherche par mots-clés + vecteurs déjà calculés
                    meta["index_partiel"] = round(100 * (doc["progress"] or 0))
                meta["sources"] = [{"page": h.page_no, "section": h.section, "extrait": h.text[:400],
                                    "similarite": round(h.similarity, 3)} for h in hits]
                yield sse("sources", meta["sources"])
                relevant = [h for h in hits if h.similarity >= settings.min_similarity or h.fts_rank is not None]
                if not relevant:
                    text = (rag.ABSENT + " Aucun passage suffisamment proche de la question n'a été trouvé."
                            if lang == "fr" else langues.LANGUES[lang][1])
                    meta["absent"] = True
                    yield sse("token", {"t": text})
                else:
                    msgs = rag.build_messages(question, relevant, history, doc["name"], lang=lang)
                    raw = ""
                    for piece in llm.chat_stream(msgs, max_tokens=settings.max_answer_tokens):
                        raw += piece
                        yield sse("token", {"t": piece})
                    if not raw.strip():
                        raise llm.LlmUnavailable("le modèle n'a renvoyé aucun texte (réponse interrompue). Réessayez.")
                    raw, cut = rag.strip_unrequested_interpretation(raw, question)
                    if cut:
                        meta["interpretation_retiree"] = True
                    checked = rag.check_answer(raw, relevant)
                    pages = {r["page_no"]: r["text"] for r in
                             db.all("SELECT page_no, text FROM pages WHERE doc_id=?", (doc["id"],))}
                    g = rag.ground(checked.text, pages)
                    text = g.text
                    got = langues.check_lang(text, lang)
                    if got != lang:                      # le modèle a ignoré la consigne de langue
                        meta["langue"] = got
                        meta["langue_demandee"] = langue
                    flags = list(checked.flags)
                    if g.corrections:
                        flags.append("citations_corrigees")
                    if g.unfound_numbers:
                        flags.append("chiffres_non_trouves")
                    cited = sorted({int(m.group(1)) for m in rag._CITE.finditer(text)})
                    meta.update({"pages_citees": cited, "pages_invalides": checked.invalid_pages,
                                 "corrections": g.corrections, "chiffres_non_trouves": g.unfound_numbers,
                                 "absent": checked.absent, "flags": flags})
        except llm.LlmUnavailable as e:
            meta["flags"].append("erreur")
            text = (text + "\n\n" if text else "") + f"Le moteur d'IA ne répond pas : {e}"
            yield sse("error", {"detail": str(e)})
        meta["duree_s"] = round(time.time() - t0, 1)
        meta["modele"] = llm.model_name()
        if providers.CURRENT["provider"] is not None:
            meta["fournisseur"] = providers.CURRENT["provider"].nom
        if not text.strip():
            text = "Aucune réponse n'a été produite. Réessayez."
            meta["flags"].append("erreur")
        mid, now = new_id(), time.time()
        db.run("INSERT INTO messages(id, conversation_id, role, content, meta, created_at) VALUES (?,?,?,?,?,?)",
               (mid, conv["id"], "assistant", text, json.dumps(meta, ensure_ascii=False), now))
        db.run("UPDATE conversations SET updated_at=? WHERE id=?", (now, conv["id"]))
        yield sse("final", {"id": mid, "content": text, "meta": meta})

    def _save_answer(conv: dict, text: str, meta: dict, t0: float):
        meta["duree_s"] = round(time.time() - t0, 1)
        meta["modele"] = llm.model_name()
        if providers.CURRENT["provider"] is not None:
            meta["fournisseur"] = providers.CURRENT["provider"].nom
        if not text.strip():
            text = "Aucune réponse n'a été produite. Réessayez."
            meta["flags"].append("erreur")
        mid, now = new_id(), time.time()
        db.run("INSERT INTO messages(id, conversation_id, role, content, meta, created_at) VALUES (?,?,?,?,?,?)",
               (mid, conv["id"], "assistant", text, json.dumps(meta, ensure_ascii=False), now))
        db.run("UPDATE conversations SET updated_at=? WHERE id=?", (now, conv["id"]))
        return sse("final", {"id": mid, "content": text, "meta": meta})

    def _answer_multi(conv: dict, question: str, langue: str | None = None, mode: str | None = None):
        """Réponse à partir de plusieurs documents : passages de chacun, citations [D1, p. 4] vérifiées."""
        t0 = time.time()
        lang = langues.answer_lang(langue)
        docs = conv_docs(conv["id"])
        history = [{"role": m["role"], "content": m["content"]} for m in messages_of(conv["id"]) if m["content"].strip()]
        if history and history[-1]["role"] == "user":
            history = history[:-1]
        meta: dict = {"sources": [], "flags": [], "multi": True, "langue": lang}
        if langue and langue != lang:
            meta["langue_demandee"] = langue
        text = ""
        try:
            ready = [d for d in docs if d["indexed"] or d["texte_pret"]]
            waiting = [d for d in docs if d not in ready]
            if waiting:
                meta["documents_en_attente"] = [d["label"] for d in waiting]
            if not ready:
                text = ("Aucun des documents choisis n'est encore lisible : leur texte est en cours d'extraction. "
                        "Posez votre question dans un instant." if docs else
                        "Cette conversation n'a plus de document. Ajoutez-en un pour poser une question.")
                yield sse("token", {"t": text})
            elif mode == "resume" or rag.wants_full_summary(question):
                parts, missing = [], []
                for d in ready:
                    s = (db.one("SELECT content FROM summaries WHERE doc_id=? AND kind='court'", (d["id"],))
                         or db.one("SELECT content FROM summaries WHERE doc_id=? AND kind='fiche'", (d["id"],)))
                    if s:
                        parts.append(f"### {d['label']} — {d['name']}\n\n{s['content']}")
                    else:
                        missing.append(d)
                        if not queue.pending("summary", d["id"], '"court"'):
                            queue.submit("summary", {"doc_id": d["id"], "kind": "court"}, priority=1)
                text = "Voici le résumé de chaque document :\n\n" + "\n\n".join(parts) if parts else ""
                if missing:
                    text += ("\n\n" if text else "") + "Résumé en préparation pour : " + \
                        ", ".join(f"{d['label']} ({d['name']})" for d in missing) + \
                        ". Il apparaîtra dans l'onglet Résumés de chaque document."
                meta["mode"] = "resume"
                meta["langue"] = "fr"                    # les résumés sont rédigés en français
                yield sse("token", {"t": text})
            else:
                query = question
                last_user = next((m["content"] for m in reversed(history) if m["role"] == "user"), None)
                if last_user and len(question.split()) < 7:
                    query = f"{last_user}\n{question}"
                small = providers.CURRENT["context"] < 8000
                k = 5 if small else min(10, max(settings.top_k, 2 * len(ready) + 2))
                labels = {d["id"]: d["label"] for d in ready}
                names = {d["id"]: d["name"] for d in ready}
                hits = retrieval.search_multi(db, [d["id"] for d in ready], query, k=k,
                                              per_doc=3 if small else 4, min_similarity=settings.min_similarity)
                meta["sources"] = [{"doc": labels[h.doc_id], "doc_id": h.doc_id, "page": h.page_no,
                                    "section": h.section, "extrait": h.text[:400],
                                    "similarite": round(h.similarity, 3)} for h in hits]
                yield sse("sources", meta["sources"])
                if not hits:
                    text = (rag.ABSENT_MULTI + " Aucun passage suffisamment proche de la question n'a été trouvé."
                            if lang == "fr" else langues.LANGUES[lang][2])
                    meta["absent"] = True
                    yield sse("token", {"t": text})
                else:
                    msgs = rag.build_messages_multi(question, [(h.doc_id, h) for h in hits], labels, names, history, lang=lang)
                    raw = ""
                    for piece in llm.chat_stream(msgs, max_tokens=settings.max_answer_tokens + 300):
                        raw += piece
                        yield sse("token", {"t": piece})
                    if not raw.strip():
                        raise llm.LlmUnavailable("le modèle n'a renvoyé aucun texte (réponse interrompue). Réessayez.")
                    raw, cut = rag.strip_unrequested_interpretation(raw, question)
                    if cut:
                        meta["interpretation_retiree"] = True
                    allowed = {(labels[h.doc_id], h.page_no) for h in hits}
                    checked = rag.check_answer_multi(raw, allowed, hits)
                    pages_by_label = {}
                    for d in ready:
                        pages_by_label[d["label"]] = {r["page_no"]: r["text"] for r in
                                                      db.all("SELECT page_no, text FROM pages WHERE doc_id=?", (d["id"],))}
                    g = rag.ground_multi(checked.text, pages_by_label)
                    text = g.text
                    got = langues.check_lang(text, lang)
                    if got != lang:
                        meta["langue"] = got
                        meta["langue_demandee"] = langue
                    flags = list(checked.flags)
                    if g.corrections:
                        flags.append("citations_corrigees")
                    if g.unfound_numbers:
                        flags.append("chiffres_non_trouves")
                    cited = sorted({(f"D{m.group(1)}", int(m.group(2))) for m in rag.CITE_MULTI.finditer(text)},
                                   key=lambda x: (int(x[0][1:]), x[1]))
                    meta.update({"citations": [{"doc": d, "page": p} for d, p in cited],
                                 "documents_cites": sorted({d for d, _ in cited}, key=lambda x: int(x[1:])),
                                 "pages_invalides": checked.invalid, "corrections": g.corrections,
                                 "chiffres_non_trouves": g.unfound_numbers, "absent": checked.absent, "flags": flags})
        except llm.LlmUnavailable as e:
            meta["flags"].append("erreur")
            text = (text + "\n\n" if text else "") + f"Le moteur d'IA ne répond pas : {e}"
            yield sse("error", {"detail": str(e)})
        yield _save_answer(conv, text, meta, t0)

    @app.post("/api/conversations/{cid}/ask")
    def ask(cid: str, req: AskReq):
        conv = conv_or_404(cid)
        q = req.question.strip()
        if not q:
            raise HTTPException(400, "Question vide.")
        if len(q) > 4000:
            raise HTTPException(400, "Question trop longue (4 000 caractères maximum).")
        now = time.time()
        db.run("INSERT INTO messages(id, conversation_id, role, content, created_at) VALUES (?,?,?,?,?)",
               (new_id(), cid, "user", q, now))
        if conv["title"] == "Nouvelle conversation":
            db.run("UPDATE conversations SET title=? WHERE id=?", (q[:70] + ("…" if len(q) > 70 else ""), cid))
        db.log("question", {"conversation": cid})
        return StreamingResponse(_detached(answer_stream(conv, q, req.langue, req.mode)), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.post("/api/conversations/{cid}/regenerate")
    def regenerate(cid: str, req: RegenReq | None = None):
        conv = conv_or_404(cid)
        msgs = messages_of(cid)
        if not msgs:
            raise HTTPException(400, "Rien à régénérer.")
        if msgs[-1]["role"] == "assistant":
            db.run("DELETE FROM messages WHERE id=?", (msgs[-1]["id"],))
            msgs = msgs[:-1]
        last_q = next((m["content"] for m in reversed(msgs) if m["role"] == "user"), None)
        if not last_q:
            raise HTTPException(400, "Aucune question à reprendre.")
        return StreamingResponse(_detached(answer_stream(conv, last_q, req.langue if req else None)), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.get("/api/conversations/{cid}/export")
    def export_conv(cid: str):
        c = conv_or_404(cid)
        if c["multi"]:
            names = {d["label"]: d["name"] for d in c["documents"]}
            lines = [f"# {c['title']}", "", "Documents :", *[f"- {lab} : {n}" for lab, n in names.items()], "",
                     f"Exporté le {time.strftime('%d/%m/%Y %H:%M')} depuis DocVault", ""]
        else:
            doc = db.one("SELECT name FROM documents WHERE id=?", (c["doc_id"],))
            names = {}
            lines = [f"# {c['title']}", "", f"Document : {doc['name'] if doc else '?'}  ",
                     f"Exporté le {time.strftime('%d/%m/%Y %H:%M')} depuis DocVault", ""]
        for m in messages_of(cid):
            who = "Vous" if m["role"] == "user" else "DocVault"
            content = m["content"]
            if names:   # [D1, p. 3] -> [Nom du fichier, p. 3]
                content = rag.CITE_MULTI.sub(lambda x: f"[{names.get('D' + x.group(1), 'D' + x.group(1))}, p. {x.group(2)}"
                                             + (f"-{x.group(3)}]" if x.group(3) else "]"), content)
            lines += [f"## {who}", "", content, ""]
        name = services.safe_stem(c["title"]) + ".md"
        return Response("\n".join(lines), media_type="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    # ---------- Outils PDF ----------
    @app.post("/api/pdf/{tool}")
    def run_tool(tool: str, req: ToolReq):
        try:
            return services.create_operation(db, queue, tool, req.doc_ids, req.params)
        except pdf_ops.PdfOpError as e:
            raise HTTPException(400, str(e))

    @app.post("/api/convert/{tool}")
    async def convert_files(tool: str, files: list[UploadFile] = File(...), params: str = Form("{}")):
        """Conversions vers PDF à partir de fichiers déposés (Word, Excel, PowerPoint, HTML, images)."""
        from .tools import convert as tv
        allowed = tv.OFFICE_EXT if tool == "office_pdf" else tv.IMAGE_EXT if tool == "images_pdf" else None
        if allowed is None:
            raise HTTPException(400, "Conversion inconnue.")
        if tool == "office_pdf" and not tv.office_available():
            raise HTTPException(409, "Conversion indisponible : LibreOffice n'est pas installé sur ce poste. "
                                     + (settings.office_note or "") + " Les autres outils fonctionnent normalement.")
        data, total = [], 0
        for f in files:
            name = Path(f.filename or "fichier").name[:200]
            if Path(name).suffix.lower() not in allowed:
                raise HTTPException(400, f"Format non pris en charge : {name}")
            content = await f.read()
            total += len(content)
            if total > settings.max_upload_mb * 1024 * 1024:
                raise HTTPException(413, f"Fichiers trop volumineux (limite {settings.max_upload_mb} Mo).")
            data.append((name, content))
        try:
            return services.create_operation(db, queue, tool, [], json.loads(params or "{}"), files=data)
        except (pdf_ops.PdfOpError, json.JSONDecodeError) as e:
            raise HTTPException(400, str(e))

    @app.post("/api/pdf-signature")
    async def sign_with_certificate(doc_id: str = Form(...), certificat: UploadFile = File(...),
                                    password: str = Form(""), reason: str = Form(""), location: str = Form(""),
                                    name: str = Form("")):
        """Signature électronique : le certificat et son mot de passe restent en mémoire, jamais sur disque."""
        doc_or_404(doc_id)
        p12 = await certificat.read()
        if not p12 or len(p12) > 1024 * 1024:
            raise HTTPException(400, "Certificat invalide (fichier .p12 ou .pfx attendu).")
        try:
            return services.create_operation(db, queue, "signature_electronique", [doc_id],
                                             {"reason": reason[:200], "location": location[:200], "name": name[:200]},
                                             secret={"p12": p12, "p12_password": password})
        except pdf_ops.PdfOpError as e:
            raise HTTPException(400, str(e))

    @app.get("/api/capabilities")
    def capabilities():
        from .tools import convert as tv, ocr
        office = tv.office_available()
        return {"office": office, "ocr": ocr.available(),
                "office_note": "" if office else (settings.office_note or "LibreOffice n'a pas été trouvé sur ce poste."),
                "systeme": {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux"),
                "max_upload_mb": settings.max_upload_mb, "max_pages": settings.max_pages, "version": __version__}

    @app.get("/api/documents/{doc_id}/pages-info")
    def pages_info(doc_id: str):
        from .tools import edit as te
        doc_or_404(doc_id)
        try:
            return te.pages_info(services.doc_path(doc_id))
        except Exception:
            raise HTTPException(409, "Pages illisibles (document protégé ?).")

    @app.get("/api/documents/{doc_id}/metadata")
    def metadata(doc_id: str):
        from .tools import protect as tp
        doc_or_404(doc_id)
        try:
            return tp.read_metadata(services.doc_path(doc_id))
        except pdf_ops.PdfOpError as e:
            raise HTTPException(409, str(e))

    @app.get("/api/operations")
    def operations():
        ops = db.all("SELECT * FROM operations ORDER BY created_at DESC LIMIT 200")
        for o in ops:
            o["inputs"] = json.loads(o["inputs"])
            o.pop("output_path", None)
            if o["status"] == "termine" and o["message"]:
                try:
                    o["info"] = json.loads(o["message"])
                except json.JSONDecodeError:
                    pass
                o["message"] = None
        return ops

    @app.get("/api/operations/{op_id}/download")
    def op_download(op_id: str):
        o = db.one("SELECT * FROM operations WHERE id=?", (op_id,))
        if not o or not o["output_path"] or not Path(o["output_path"]).exists():
            raise HTTPException(404, "Résultat indisponible.")
        p = Path(o["output_path"]).resolve()
        if settings.outputs_dir.resolve() not in p.parents:
            raise HTTPException(403, "Chemin refusé.")
        import mimetypes
        mt = {".pdf": "application/pdf", ".zip": "application/zip", ".csv": "text/csv",
              ".txt": "text/plain; charset=utf-8"}.get(p.suffix) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        return FileResponse(p, media_type=mt, filename=o["output_name"])

    @app.post("/api/operations/{op_id}/import")
    def op_import(op_id: str):
        """Ajoute le PDF produit par un outil à « Mes documents »."""
        o = db.one("SELECT * FROM operations WHERE id=?", (op_id,))
        if not o or not o["output_path"] or not o["output_path"].endswith(".pdf"):
            raise HTTPException(400, "Seul un résultat PDF peut être ajouté.")
        src = Path(o["output_path"])
        digest = pdf_text.sha256(src)
        ex = db.one("SELECT id FROM documents WHERE sha256=?", (digest,))
        if ex:
            return {"id": ex["id"], "doublon": True}
        doc_id = new_id()
        shutil.copyfile(src, services.doc_path(doc_id))
        pages = pdf_text.validate(services.doc_path(doc_id), settings.max_pages)
        db.run("INSERT INTO documents(id, name, sha256, size, pages, status, created_at) VALUES (?,?,?,?,?, 'fichier', ?)",
               (doc_id, o["output_name"], digest, src.stat().st_size, pages, time.time()))
        return {"id": doc_id}

    # ---------- Tâches, état, journal ----------
    @app.get("/api/jobs/{jid}")
    def job(jid: str):
        j = queue.get(jid)
        if not j:
            raise HTTPException(404, "Tâche introuvable.")
        return j

    @app.get("/api/status")
    def status():
        from .tools import convert as tv
        counts = {r["status"]: r["n"] for r in db.all("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status")}
        size = sum(f.stat().st_size for f in settings.data_dir.rglob("*") if f.is_file())
        stats = db.one("SELECT COUNT(*) AS documents, COALESCE(SUM(pages),0) AS pages, "
                       "COALESCE(SUM(indexed),0) AS analyses FROM documents")
        return {
            "version": __version__,
            "llm": _llm_status(),
            "embeddings": {"ok": llm.health(settings.embed_base)},
            "profil": settings.profile, "gpu": settings.gpu_name or None,
            "office": {"ok": tv.office_available(), "note": settings.office_note},
            "taches": counts, "donnees_octets": size, "dossier_donnees": str(settings.data_dir),
            "statistiques": stats,
            "reseau": "Accès limité à ce poste (127.0.0.1). Aucun service extérieur n'est contacté, sauf pour "
                      "télécharger un modèle quand vous le demandez (aucun document n'est envoyé).",
        }

    def _llm_status() -> dict:
        act = model_service.status(db)
        p = providers.CURRENT["provider"]
        integre = p is None or p.kind == "integre"
        reachable = llm.health(settings.llm_base) if integre else p.available()
        return {"ok": bool(reachable) and act["etat"] == "pret", "modele": act["nom"] or llm.model_name(),
                "fournisseur": act["provider_nom"], "etat": act["etat"], "contexte": act["contexte"],
                "couches_gpu": engine.gpu_layers if integre and engine.managed else None}

    # ---------- Modèles d'IA ----------
    @app.get("/api/models")
    def models(fresh: bool = False):
        hw = catalog.hardware()
        rec = catalog.recommended(hw)
        provs = model_service.inventory(db, fresh=fresh)
        builtin_files = {m["id"] for p in provs if p["kind"] == "integre" for m in p["installes"]}
        cat = []
        for e in catalog.catalog():
            cat.append({k: v for k, v in e.items() if k != "sha256"} | {
                "installe": e["fichier"] in builtin_files, "memoire_go": catalog.need_go(e),
                "evaluation": catalog.evaluate(e, hw), "recommande": e["id"] == rec})
        return {"actif": model_service.status(db), "materiel": hw, "fournisseurs": provs, "catalogue": cat,
                "telechargements": model_service.downloads(db), "disque_libre_go": catalog.disk_free_go()}

    @app.get("/api/models/active")
    def models_active():
        return model_service.status(db)

    @app.post("/api/models/active")
    def models_switch(req: ActiveReq):
        try:
            return model_service.switch(db, req.provider, req.model)
        except KeyError:
            raise HTTPException(404, "Fournisseur inconnu.")
        except ValueError as e:
            raise HTTPException(400, str(e))
        except RuntimeError as e:
            raise HTTPException(409, str(e))

    @app.post("/api/models/download")
    def models_download(req: DownloadReq):
        try:
            jid = model_service.start_download(db, queue, req.provider, req.catalogue, req.model)
        except ValueError as e:
            raise HTTPException(400, str(e))
        return {"job_id": jid}

    @app.post("/api/models/downloads/{jid}/cancel")
    def models_cancel(jid: str):
        try:
            model_service.cancel_download(db, jid)
        except KeyError:
            raise HTTPException(404, "Téléchargement introuvable.")
        return {"ok": True}

    @app.post("/api/models/providers")
    def providers_add(req: ProviderReq):
        try:
            item = providers.add_custom(db, req.nom, req.url)
        except (ValueError, llm.LlmUnavailable) as e:
            raise HTTPException(400, str(e))
        model_service.invalidate()
        return item

    @app.delete("/api/models/providers/{pid}")
    def providers_remove(pid: str):
        if not pid.startswith("autre-"):
            raise HTTPException(400, "Seuls les serveurs ajoutés à la main peuvent être retirés.")
        cur = providers.CURRENT["provider"]
        if cur is not None and cur.id == pid:
            raise HTTPException(400, "Ce serveur fournit le modèle utilisé actuellement : changez de modèle d'abord.")
        providers.remove_custom(db, pid)
        model_service.invalidate()
        return {"ok": True}

    @app.delete("/api/models/{provider}/{model:path}")
    def models_delete(provider: str, model: str):
        try:
            model_service.delete(db, provider, model)
        except KeyError:
            raise HTTPException(404, "Modèle introuvable.")
        except (ValueError, RuntimeError) as e:
            raise HTTPException(400, str(e))
        return {"ok": True}

    @app.get("/api/journal")
    def journal():
        return db.all("SELECT * FROM journal ORDER BY id DESC LIMIT 300")

    # ---------- Interface ----------
    if (FRONTEND / "assets").exists():
        app.mount("/assets", StaticFiles(directory=FRONTEND / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        f = (FRONTEND / path).resolve()
        if path and f.is_file() and FRONTEND.resolve() in f.parents:
            return FileResponse(f)
        index = FRONTEND / "index.html"
        if not index.exists():
            return PlainTextResponse("Interface non compilée : lancez la construction du frontend.", 500)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app
