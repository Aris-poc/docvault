"""Traitement en parallèle : un petit document n'attend pas un gros, interrogeable avant la fin de
l'indexation, fiche bornée pour un long document, suppression qui libère la file, priorités."""
import os
import threading
import time

import numpy as np
import pytest

os.environ.setdefault("DOCVAULT_DATA_DIR", "/tmp/docvault-test-api")

from docvault import llm, summarize  # noqa: E402
from fixtures import make_pdf  # noqa: E402
from test_api import client, fake_embed, upload  # noqa: E402,F401
from test_models import REAL_CHAT_STREAM, ask  # noqa: E402

SLOW = threading.Event()        # tant qu'il est levé, les fragments du « gros » document sont lents


def slow_embed(texts, batch=16):
    if any("Page de remplissage" in t for t in texts) and SLOW.is_set():
        time.sleep(0.4)
    return fake_embed(texts, batch)


@pytest.fixture
def slow(monkeypatch):
    from docvault import retrieval
    monkeypatch.setattr(llm, "embed", slow_embed)
    monkeypatch.setattr(retrieval.llm, "embed", slow_embed)
    SLOW.set()
    yield
    SLOW.clear()


def make_long(path, pages):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=A4)
    for i in range(1, pages + 1):
        c.setFont("Helvetica", 11)
        for k in range(12):
            c.drawString(60, 760 - 18 * k, f"Page de remplissage {i}, ligne {k} : texte du rapport annuel {path.stem}.")
        c.showPage()
    c.save()
    return path


def jobs_of(doc_ids):
    from docvault.config import settings
    from docvault.db import Database
    db = Database(settings.db_path)
    return [j for j in db.all("SELECT kind, status, payload FROM jobs") if any(d in j["payload"] for d in doc_ids)]


def status(c, did):
    return c.get(f"/api/documents/{did}").json()


def wait(cond, timeout=30, step=0.1):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(step)
    return False


def test_small_document_does_not_wait_for_a_big_one(client, slow, tmp_path):  # noqa: F811
    big = upload(client, make_long(tmp_path / "gros.pdf", 120), analyze=True)
    time.sleep(0.5)
    small = upload(client, make_pdf(tmp_path / "petit.pdf"), analyze=True)
    assert wait(lambda: status(client, small["id"])["status"] == "pret", 30), status(client, small["id"])
    assert status(client, big["id"])["status"] == "indexation"        # le gros est toujours en cours
    # le gros est déjà interrogeable (texte prêt) pendant son indexation
    b = status(client, big["id"])
    assert b["texte_pret"] == 1 and b["indexed"] == 0
    cid = client.post(f"/api/documents/{big['id']}/conversations").json()["id"]
    a = ask(client, cid, "Que contient la page de remplissage 3 ?")
    assert a["meta"].get("index_partiel") is not None and a["meta"]["sources"]
    # suppression du gros en cours d'indexation : sa tâche s'arrête au point de contrôle suivant
    client.delete(f"/api/documents/{big['id']}")
    assert wait(lambda: not any(j["status"] in ("en_attente", "en_cours") for j in jobs_of([big["id"]])), 10)


def test_delete_during_analysis_frees_the_queue(client, slow, tmp_path):  # noqa: F811
    from docvault.config import settings  # noqa: F401
    bigs = [upload(client, make_long(tmp_path / f"gros{i}.pdf", 150), analyze=True) for i in range(4)]
    time.sleep(1.0)
    waiting = upload(client, make_pdf(tmp_path / "attente.pdf"), analyze=True)
    for b in bigs:                                   # l'utilisateur supprime les gros documents
        assert client.delete(f"/api/documents/{b['id']}").status_code == 200
    t0 = time.time()
    assert wait(lambda: status(client, waiting["id"])["status"] == "pret", 20), status(client, waiting["id"])
    assert time.time() - t0 < 15
    assert wait(lambda: not any(j["status"] in ("en_attente", "en_cours") for j in jobs_of([b["id"] for b in bigs])), 10)
    jobs = jobs_of([b["id"] for b in bigs])
    assert jobs and all(j["status"] in ("annule", "termine") for j in jobs)
    assert sum(j["status"] == "annule" for j in jobs) >= 2       # arrêtées en cours de route, pas terminées


def test_long_document_fiche_reads_samples(monkeypatch):
    calls = []

    def fake_chat(messages, max_tokens=900, temperature=0.2):
        calls.append(max_tokens)
        return "- note [p. 1]"
    monkeypatch.setattr(llm, "chat", fake_chat)
    assert summarize.sample(5) == [0, 1, 2, 3, 4]
    s = summarize.sample(400)
    assert len(s) <= summarize.FAST_GROUPS and s[:3] == [0, 1, 2] and s[-1] == 399 and s == sorted(s)

    class FakeDb:
        def all(self, sql, args=()):
            if "FROM pages" in sql:
                return [{"page_no": i, "text": f"Page {i} " + "texte " * 1200} for i in range(1, 301)]
            return []

        def run(self, *a):
            return 1
    notes, coverage = summarize.build_notes(FakeDb(), "d", lambda p, m: None, fast=True)
    assert len(calls) <= summarize.FAST_GROUPS and coverage and "300 pages" in coverage
    calls.clear()
    notes, coverage = summarize.build_notes(FakeDb(), "d", lambda p, m: None, fast=False)
    assert len(calls) == summarize.FULL_GROUPS and coverage      # 300 lectures possibles : plafonné à 60


def test_user_summary_request_jumps_the_queue(client, tmp_path):  # noqa: F811
    doc = upload(client, make_pdf(tmp_path / "prio.pdf"), analyze=True)
    assert wait(lambda: status(client, doc["id"])["texte_pret"] == 1, 20)
    auto = [j for j in jobs_of([doc["id"]]) if j["kind"] == "summary"]
    assert auto                                   # fiche automatique lancée dès le texte extrait
    from docvault.config import settings
    from docvault.db import Database
    db = Database(settings.db_path)
    prios = [r["priority"] for r in db.all("SELECT priority, payload FROM jobs WHERE kind='summary'")
             if doc["id"] in r["payload"] and '"auto": true' in r["payload"]]
    assert prios and all(p >= 10 for p in prios)  # après les demandes de l'utilisateur (priorité 1)
    r = client.post(f"/api/documents/{doc['id']}/summaries", json={"kind": "points"})
    assert r.status_code == 200
    j = db.one("SELECT priority FROM jobs WHERE id=?", (r.json()["job_id"],))
    assert j["priority"] == 1


def test_long_job_yields_to_an_urgent_one(tmp_path):
    """Une fiche longue cède sa place à une plus urgente, puis reprend sans refaire le travail fait."""
    from docvault.db import Database
    from docvault.jobs import JobQueue, JobYield
    db = Database(tmp_path / "q.db")
    q = JobQueue(db, workers={"resume": 1})
    order, done_steps = [], {"long": 0}

    def handler(payload, progress):
        if payload["name"] == "long":
            for i in range(done_steps["long"], 20):
                progress(i / 20, "lecture")
                if q.more_urgent("resume", payload["priority"]):
                    raise JobYield()
                time.sleep(0.05)
                done_steps["long"] = i + 1
        order.append(payload["name"])
        return {}
    q.register("summary", "resume", handler)
    q.start()
    q.submit("summary", {"name": "long"}, priority=17)
    time.sleep(0.3)
    q.submit("summary", {"name": "urgent"}, priority=1)
    assert wait(lambda: order == ["urgent", "long"], 10), order
    assert done_steps["long"] == 20
    q.stop()


def test_job_interrupted_by_shutdown_resumes_next_start(tmp_path):
    from docvault.db import Database
    from docvault.jobs import JobQueue
    db = Database(tmp_path / "q.db")
    q = JobQueue(db, workers={"indexation": 1})
    started = threading.Event()

    def handler(payload, progress):
        started.set()
        while not q.stopping:
            time.sleep(0.02)
        raise ConnectionError("moteur arrêté")        # ce que voit une tâche quand DocVault se ferme
    q.register("embed", "indexation", handler)
    q.start()
    jid = q.submit("embed", {"doc_id": "x"})
    assert started.wait(5)
    q.stop()
    assert wait(lambda: db.one("SELECT status FROM jobs WHERE id=?", (jid,))["status"] == "en_attente", 5)


def test_chat_question_preempts_background_summary(monkeypatch):
    """Une question du chat n'attend pas la fin d'une rédaction de résumé : celle-ci s'interrompt et recommence."""
    from docvault import providers
    calls = {"n": 0}

    class Slow(providers.Provider):
        def chat_stream(self, model, messages, max_tokens, temperature):
            calls["n"] += 1
            for i in range(200):
                time.sleep(0.01)
                yield "x"
    p = Slow("lent", "openai", "Lent", "http://127.0.0.1:9")
    monkeypatch.setitem(providers.CURRENT, "provider", p)
    monkeypatch.setattr(llm, "chat_stream", REAL_CHAT_STREAM)
    result = {}
    t = threading.Thread(target=lambda: result.setdefault("r", llm.chat([{"role": "user", "content": "r"}])))
    t.start()
    time.sleep(0.3)                     # la rédaction du résumé est en cours
    llm.chat_started()
    t0 = time.time()
    got = "".join(providers.chat_stream([{"role": "user", "content": "q"}], 10, 0.2))
    llm.chat_finished()
    assert time.time() - t0 < 3.5 and got == "x" * 200      # la question est servie sans attendre la fin du résumé
    t.join(15)
    assert result["r"] == "x" * 200 and calls["n"] >= 3     # le résumé a recommencé après la question
