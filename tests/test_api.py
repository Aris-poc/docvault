"""Test d'intégration de l'API avec un moteur d'IA simulé (rapide, déterministe).

Le test avec le vrai moteur est dans scripts/e2e_reel.py.
"""
import hashlib
import json
import os
import time

import numpy as np
import pytest

os.environ.setdefault("DOCVAULT_DATA_DIR", "/tmp/docvault-test-api")

from docvault import llm  # noqa: E402
from fixtures import make_pdf, make_simple  # noqa: E402


def fake_embed(texts, batch=16):
    out = []
    for t in texts:
        v = np.zeros(64, dtype=np.float32)
        for w in t.lower().split():
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 64] += 1
        out.append(v / (np.linalg.norm(v) or 1))
    return np.vstack(out)


def fake_stream(messages, max_tokens=900, temperature=0.2, background=False):
    user = messages[-1]["content"]
    if "<extraits>" in user:
        page = user.split('page="')[1].split('"')[0]
        for piece in [f"Selon le document, la réponse figure ici [p. {page}]", " et pas là [p. 999]."]:
            yield piece
    else:
        yield "Résumé fidèle du contrat [p. 1]."


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    import shutil
    shutil.rmtree(os.environ["DOCVAULT_DATA_DIR"], ignore_errors=True)
    llm.embed = fake_embed
    llm.chat_stream = fake_stream
    from docvault import retrieval
    retrieval.llm.embed = fake_embed
    from fastapi.testclient import TestClient
    from docvault.app import create_app
    from docvault.config import settings
    settings.ensure_dirs()
    app = create_app()
    with TestClient(app, base_url="http://127.0.0.1") as c:
        c.secret = settings.secret()
        c.cookies.set("docvault_session", c.secret)
        yield c


def wait_job(c, jid, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        j = c.get(f"/api/jobs/{jid}").json()
        if j["status"] in ("termine", "erreur"):
            return j
        time.sleep(0.2)
    raise AssertionError("tâche trop longue")


def test_security(client):
    from fastapi.testclient import TestClient
    client.cookies.clear()
    assert client.get("/api/documents").status_code == 401
    assert client.get("/auth?t=mauvais").status_code == 403
    r = client.get(f"/auth?t={client.secret}", follow_redirects=False)
    assert r.status_code == 303 and "docvault_session" in r.headers["set-cookie"]
    assert client.get("/api/documents").status_code == 200
    evil = TestClient(client.app, base_url="http://attaquant.example")
    assert evil.get("/api/documents").status_code == 403
    r = client.delete("/api/documents/x", headers={"origin": "http://attaquant.example"})
    assert r.status_code == 403


def test_full_flow(client, tmp_path):
    pdf = make_pdf(tmp_path / "contrat.pdf", injection=True)
    with open(pdf, "rb") as f:
        r = client.post("/api/documents", files=[("files", ("contrat.pdf", f, "application/pdf"))],
                        data={"analyze": "true"})
    res = r.json()["results"][0]
    doc_id = res["id"]
    assert res["pages"] == 6
    # doublon détecté
    with open(pdf, "rb") as f:
        r2 = client.post("/api/documents", files=[("files", ("copie.pdf", f, "application/pdf"))],
                         data={"analyze": "false"})
    assert r2.json()["results"][0]["doublon"]
    # fichier invalide refusé
    r3 = client.post("/api/documents", files=[("files", ("faux.pdf", b"pas un pdf", "application/pdf"))])
    assert "error" in r3.json()["results"][0], r3.text

    end = time.time() + 30
    while client.get(f"/api/documents/{doc_id}").json()["status"] != "pret":
        assert time.time() < end, client.get(f"/api/documents/{doc_id}").json()
        time.sleep(0.2)
    # la fiche est générée automatiquement après l'indexation
    end = time.time() + 30
    while True:
        s = {x["kind"]: x for x in client.get(f"/api/documents/{doc_id}/summaries").json()}
        if s["fiche"]["summary"]:
            break
        assert time.time() < end
        time.sleep(0.2)
    assert "[p. 1]" in s["fiche"]["summary"]["content"]

    assert client.get(f"/api/documents/{doc_id}/pages/2.png?w=200").headers["content-type"] == "image/png"

    conv = client.post(f"/api/documents/{doc_id}/conversations").json()
    with client.stream("POST", f"/api/conversations/{conv['id']}/ask",
                       json={"question": "Quel est le prix forfaitaire de la prestation ?"}) as r:
        body = "".join(r.iter_text())
    assert "event: final" in body, body[:1500]
    final = json.loads(body.split("event: final\ndata: ")[1].split("\n")[0])
    assert final["meta"]["pages_invalides"] == [999]          # page inventée retirée
    assert "[p. 999]" not in final["content"]
    assert final["meta"]["pages_citees"]
    assert any(s["page"] == 3 for s in final["meta"]["sources"])  # l'article 2 (prix) est en page 3

    with client.stream("POST", f"/api/conversations/{conv['id']}/ask",
                       json={"question": "Quelles règles de confidentialité ?"}) as r:
        body = "".join(r.iter_text())
    assert "event: final" in body, body[:1500]
    final = json.loads(body.split("event: final\ndata: ")[1].split("\n")[0])
    if any(s["page"] == 5 for s in final["meta"]["sources"]):
        assert "injection_suspectee" in final["meta"]["flags"]

    full = client.get(f"/api/conversations/{conv['id']}").json()
    assert [m["role"] for m in full["messages"]] == ["user", "assistant", "user", "assistant"]
    assert "DocVault" in client.get(f"/api/conversations/{conv['id']}/export").text

    # suppression en cascade
    assert client.delete(f"/api/documents/{doc_id}").status_code == 200
    assert client.get(f"/api/conversations/{conv['id']}").status_code == 404
    from docvault.app import create_app  # noqa: F401
    db = client.app.state.db
    assert db.one("SELECT COUNT(*) AS n FROM chunks WHERE doc_id=?", (doc_id,))["n"] == 0
    assert db.one("SELECT COUNT(*) AS n FROM chunks_fts WHERE chunks_fts MATCH 'prestation'")["n"] == 0


def test_pdf_tools(client, tmp_path):
    ids = []
    for n in (3, 2):
        p = make_simple(tmp_path / f"s{n}.pdf", n)
        with open(p, "rb") as f:
            ids.append(client.post("/api/documents", files=[("files", (p.name, f, "application/pdf"))],
                                   data={"analyze": "false"}).json()["results"][0]["id"])
    r = client.post("/api/pdf/fusionner", json={"doc_ids": ids}).json()
    j = wait_job(client, r["job_id"])
    assert j["status"] == "termine"
    dl = client.get(f"/api/operations/{r['op_id']}/download")
    assert dl.status_code == 200 and dl.content[:5] == b"%PDF-"
    bad = client.post("/api/pdf/supprimer", json={"doc_ids": [ids[0]], "params": {"pages": "1-3"}}).json()
    j = wait_job(client, bad["job_id"])
    assert j["status"] == "erreur" and "toutes les pages" in j["message"]
    imp = client.post(f"/api/operations/{r['op_id']}/import").json()
    assert client.get(f"/api/documents/{imp['id']}").json()["pages"] == 5
    ops = client.get("/api/operations").json()
    assert {o["status"] for o in ops} == {"termine", "erreur"}


def test_empty_model_output_is_an_error_not_a_message(client, tmp_path):
    from docvault import llm as L
    pdf = make_pdf(tmp_path / "c2.pdf")
    with open(pdf, "rb") as f:
        doc_id = client.post("/api/documents", files=[("files", ("c2.pdf", f, "application/pdf"))],
                             data={"analyze": "true"}).json()["results"][0]["id"]
    end = time.time() + 30
    while client.get(f"/api/documents/{doc_id}").json()["status"] != "pret":
        assert time.time() < end
        time.sleep(0.2)
    conv = client.post(f"/api/documents/{doc_id}/conversations").json()
    saved = L.chat_stream
    L.chat_stream = lambda *a, **k: iter([])
    try:
        with client.stream("POST", f"/api/conversations/{conv['id']}/ask", json={"question": "Quel est le prix ?"}) as r:
            body = "".join(r.iter_text())
    finally:
        L.chat_stream = saved
    assert "event: error" in body
    final = json.loads(body.split("event: final\ndata: ")[1].split("\n")[0])
    assert final["content"].strip() and "erreur" in final["meta"]["flags"]


def upload(client, path, analyze=False):
    with open(path, "rb") as f:
        return client.post("/api/documents", files=[("files", (path.name, f, "application/pdf"))],
                           data={"analyze": "true" if analyze else "false"}).json()["results"][0]


def test_protection_never_stores_password_and_unlock_flow(client, tmp_path):
    doc = upload(client, make_simple(tmp_path / "p.pdf", 2))
    r = client.post("/api/pdf/proteger", json={"doc_ids": [doc["id"]], "params": {"user_password": "Tr3sSecret!"}}).json()
    assert wait_job(client, r["job_id"])["status"] == "termine"
    db = client.app.state.db
    dump = json.dumps(db.all("SELECT * FROM operations"), ensure_ascii=False) + json.dumps(db.all("SELECT payload FROM jobs"), ensure_ascii=False)
    i = dump.find("Tr3sSecret!")
    assert i < 0, dump[max(0, i - 300):i + 50]
    assert "••••" in dump
    # le PDF protégé peut être importé puis déverrouillé
    prot = settings_outputs() / r["op_id"]
    pfile = next(prot.glob("*_protege.pdf"))
    imp = upload(client, pfile)
    d = client.get(f"/api/documents/{imp['id']}").json()
    assert d["pages"] == 0 and "Déverrouiller" in d["message"]
    assert client.post(f"/api/documents/{imp['id']}/analyze").status_code == 409
    bad = client.post("/api/pdf/deverrouiller", json={"doc_ids": [imp["id"]], "params": {"password": "faux"}}).json()
    assert "incorrect" in wait_job(client, bad["job_id"])["message"]
    ok = client.post("/api/pdf/deverrouiller", json={"doc_ids": [imp["id"]], "params": {"password": "Tr3sSecret!"}}).json()
    assert wait_job(client, ok["job_id"])["status"] == "termine"
    ops = client.get("/api/operations").json()
    assert all("Tr3sSecret" not in json.dumps(o) for o in ops)


def settings_outputs():
    from docvault.config import settings
    return settings.outputs_dir


def test_convert_upload_and_editor_endpoints(client, tmp_path):
    from PIL import Image
    Image.new("RGB", (400, 300), (10, 120, 200)).save(tmp_path / "photo.png")
    with open(tmp_path / "photo.png", "rb") as f:
        r = client.post("/api/convert/images_pdf", files=[("files", ("photo.png", f, "image/png"))],
                        data={"params": "{}"}).json()
    assert wait_job(client, r["job_id"])["status"] == "termine"
    assert client.get(f"/api/operations/{r['op_id']}/download").content[:5] == b"%PDF-"
    assert client.post("/api/convert/images_pdf", files=[("files", ("x.exe", b"MZ", "application/x"))]).status_code == 400
    caps = client.get("/api/capabilities").json()
    assert {"office", "ocr", "office_note", "systeme", "max_upload_mb", "max_pages", "version"} == set(caps)
    assert caps["max_upload_mb"] == 400 and caps["max_pages"] == 4000
    doc = upload(client, make_simple(tmp_path / "e.pdf", 2))
    info = client.get(f"/api/documents/{doc['id']}/pages-info").json()
    assert len(info) == 2 and 590 < info[0]["w"] < 600
    e = client.post("/api/pdf/editer", json={"doc_ids": [doc["id"]], "params": {
        "elements": [{"type": "text", "page": 1, "x": .1, "y": .1, "text": "Bonjour"}],
        "page_numbers": {"format": "{page}/{total}"}}}).json()
    j = wait_job(client, e["job_id"])
    assert j["status"] == "termine" and j["result"]["info"]["elements"] == 1
    ops = client.get("/api/operations").json()
    assert any(o["inputs"]["params"].get("elements") == "1 élément(s)" for o in ops)
    w = client.post("/api/pdf/pdf_word", json={"doc_ids": [doc["id"]]}).json()
    assert wait_job(client, w["job_id"])["status"] == "termine"
    dl = client.get(f"/api/operations/{w['op_id']}/download")
    assert dl.headers["content-type"].startswith("application/vnd.openxmlformats")


@pytest.mark.skipif(not __import__("docvault.tools.ocr", fromlist=["x"]).available(), reason="modèles OCR absents")
def test_scanned_pdf_is_analysed_with_ocr(client, tmp_path):
    import pypdfium2 as pdfium
    src = make_pdf(tmp_path / "c.pdf")
    d = pdfium.PdfDocument(str(src))
    imgs = [d[i].render(scale=150 / 72).to_pil().convert("RGB") for i in (1, 2)]
    d.close()
    imgs[0].save(tmp_path / "scan.pdf", "PDF", resolution=150, save_all=True, append_images=imgs[1:])
    doc = upload(client, tmp_path / "scan.pdf", analyze=True)
    end = time.time() + 120
    while (st := client.get(f"/api/documents/{doc['id']}").json())["status"] != "pret":
        assert st["status"] != "erreur" and time.time() < end, st
        time.sleep(0.5)
    assert "OCR" in st["message"] and st["text_pages"] == 2
    t = client.app.state.db.one("SELECT text FROM pages WHERE doc_id=? AND page_no=2", (doc["id"],))["text"]
    assert "48 500" in t


def test_failed_analysis_can_be_restarted(client, tmp_path):
    from docvault import llm as L
    saved = L.embed

    def down(*a, **k):
        raise L.LlmUnavailable("Serveur d'embeddings injoignable")
    L.embed = down
    import docvault.retrieval as R
    try:
        doc = upload(client, make_pdf(tmp_path / "panne.pdf"), analyze=True)
        end = time.time() + 30
        while (d := client.get(f"/api/documents/{doc['id']}").json())["status"] != "erreur":
            assert time.time() < end, d
            time.sleep(0.2)
        assert "Relancez l'analyse" in d["message"]
    finally:
        L.embed = saved
    assert client.post(f"/api/documents/{doc['id']}/analyze").status_code == 200
    end = time.time() + 30
    while client.get(f"/api/documents/{doc['id']}").json()["status"] != "pret":
        assert time.time() < end
        time.sleep(0.2)


def test_office_missing_is_explained(client, monkeypatch):
    from docvault.config import settings
    from docvault.tools import convert as tv
    monkeypatch.setattr(tv, "office_available", lambda: False)
    monkeypatch.setattr(settings, "office_note", "Non installé : ce poste a 6 Go de mémoire vive.")
    caps = client.get("/api/capabilities").json()
    assert caps["office"] is False and "6 Go" in caps["office_note"] and caps["systeme"] in ("linux", "macos", "windows")
    st = client.get("/api/status").json()
    assert st["office"] == {"ok": False, "note": "Non installé : ce poste a 6 Go de mémoire vive."}
    r = client.post("/api/convert/office_pdf", files={"files": ("a.txt", b"bonjour", "text/plain")})
    assert r.status_code == 409 and "LibreOffice" in r.json()["detail"] and "6 Go" in r.json()["detail"]
    # les conversions qui n'utilisent pas LibreOffice restent disponibles
    assert client.get("/api/capabilities").json()["ocr"] in (True, False)


def test_answer_saved_even_if_page_closed(client, tmp_path):
    """Quitter la page pendant la réponse ne doit pas laisser la question sans réponse."""
    doc = upload(client, make_pdf(tmp_path / "ferme.pdf"), analyze=True)
    end = time.time() + 30
    while client.get(f"/api/documents/{doc['id']}").json()["status"] != "pret":
        assert time.time() < end
        time.sleep(0.2)
    cid = client.post(f"/api/documents/{doc['id']}/conversations").json()["id"]
    with client.stream("POST", f"/api/conversations/{cid}/ask", json={"question": "Quel est le prix ?"}) as r:
        next(r.iter_lines())                  # on lit le début puis on ferme la page
    end = time.time() + 10
    while len(client.get(f"/api/conversations/{cid}").json()["messages"]) < 2:
        assert time.time() < end, "réponse perdue"
        time.sleep(0.1)
