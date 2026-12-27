"""Modèles d'IA : catalogue et compatibilité, fournisseurs (Ollama, serveur compatible OpenAI),
changement de modèle sans perte de l'historique, téléchargements (reprise, empreinte, annulation)."""
import hashlib
import json
import os
import time

import pytest

os.environ.setdefault("DOCVAULT_DATA_DIR", "/tmp/docvault-test-api")

from docvault import catalog, llm, model_service, providers  # noqa: E402
from fake_servers import FakeOllama, FakeOpenAI, fake_hf, serve  # noqa: E402
from fixtures import make_pdf  # noqa: E402
from test_api import fake_embed  # noqa: E402

REAL_CHAT_STREAM = llm.chat_stream          # capturé avant que test_api ne le remplace


def wait_job(c, jid, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        j = c.get(f"/api/jobs/{jid}").json()
        if j["status"] in ("termine", "erreur"):
            return j
        time.sleep(0.1)
    raise AssertionError("tâche trop longue")


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    from docvault import retrieval
    from docvault.config import settings
    saved = (llm.chat_stream, llm.embed, retrieval.llm.embed, settings.ollama_url, settings.models_dir)
    ollama, ollama_url = serve(FakeOllama)
    other, other_url = serve(FakeOpenAI)
    settings.ollama_url = ollama_url
    settings.models_dir = str(tmp_path_factory.mktemp("modeles"))
    llm.chat_stream = REAL_CHAT_STREAM
    llm.embed = retrieval.llm.embed = fake_embed
    from fastapi.testclient import TestClient
    from docvault.app import create_app
    app = create_app()
    with TestClient(app, base_url="http://127.0.0.1") as c:
        c.cookies.set("docvault_session", settings.secret())
        c.other_url = other_url
        yield c
    llm.chat_stream, llm.embed, retrieval.llm.embed, settings.ollama_url, settings.models_dir = saved
    ollama.shutdown()
    other.shutdown()


def test_evaluation_depends_on_hardware():
    cpu8 = {"ram_go": 7.8, "vram_go": 0, "type": "cpu"}
    rtx4 = {"ram_go": 16, "vram_go": 4, "type": "nvidia"}
    mac32 = {"ram_go": 32, "vram_go": 0, "type": "apple"}
    get = catalog.by_id
    assert catalog.evaluate(get("gemma-4-e2b"), cpu8)["niveau"] == "correct"
    assert catalog.evaluate(get("ministral-3-14b"), cpu8)["niveau"] == "trop_lourd"
    assert catalog.evaluate(get("ministral-3-3b"), rtx4)["niveau"] == "rapide"
    assert catalog.evaluate(get("ministral-3-8b"), rtx4)["niveau"] in ("correct", "lent")
    assert catalog.evaluate(get("qwen3-30b-a3b-2507"), rtx4)["niveau"] == "trop_lourd"
    assert catalog.evaluate(get("gemma-4-26b-a4b"), mac32)["niveau"] == "rapide"
    assert catalog.recommended(rtx4) == "ministral-3-3b"
    assert catalog.recommended(mac32) == "qwen3-30b-a3b-2507"
    assert catalog.recommended(cpu8) == "ministral-3-3b"
    for e in catalog.catalog():            # catalogue complet et vérifiable
        assert len(e["sha256"]) == 64 and e["licence"] == "Apache-2.0" and e["fichier"].endswith(".gguf")


def test_models_page_lists_providers_and_catalog(env):
    d = env.get("/api/models").json()
    by_id = {p["id"]: p for p in d["fournisseurs"]}
    assert by_id["ollama"]["disponible"] and by_id["ollama"]["installes"][0]["id"] == "ministral-3:3b"
    assert by_id["integre"]["peut_telecharger"] and by_id["ollama"]["peut_telecharger"]
    assert not by_id["lmstudio"]["peut_telecharger"]
    assert len(d["catalogue"]) == 9 and all("sha256" not in e for e in d["catalogue"])
    assert sum(e["recommande"] for e in d["catalogue"]) == 1
    assert {"ram_go", "type"} <= set(d["materiel"])


def test_switch_providers_keeps_conversation(env):
    r = env.post("/api/models/active", json={"provider": "ollama", "model": "ministral-3:3b"})
    assert r.status_code == 200 and r.json()["etat"] == "pret"
    assert env.get("/api/models/active").json()["provider"] == "ollama"
    doc = env.post("/api/documents", files={"files": ("contrat.pdf", make_pdf_bytes(), "application/pdf")},
                   data={"analyze": "true"}).json()["results"][0]
    end = time.time() + 30
    while env.get(f"/api/documents/{doc['id']}").json()["status"] != "pret":
        assert time.time() < end
        time.sleep(0.2)
    cid = env.post(f"/api/documents/{doc['id']}/conversations").json()["id"]
    a1 = ask(env, cid, "Quel est le prix du contrat ?")
    assert "Réponse d'Ollama (ministral-3:3b)" in a1["content"] and a1["meta"]["fournisseur"] == "Ollama"
    assert FakeOllama.last_chat["options"]["num_ctx"] == 8192 and FakeOllama.last_chat["think"] is False

    # serveur compatible OpenAI ajouté à la main (comme LM Studio, vLLM, LocalAI…)
    assert env.post("/api/models/providers", json={"nom": "Mon serveur", "url": "http://exemple.com:8000"}).status_code == 400
    prov = env.post("/api/models/providers", json={"nom": "Mon serveur", "url": env.other_url + "/v1"}).json()
    assert prov["url"] == env.other_url
    assert env.post("/api/models/active", json={"provider": prov["id"], "model": "modele-local-7b"}).json()["etat"] == "pret"
    a2 = ask(env, cid, "Et la durée ?")
    assert "Réponse du serveur local (modele-local-7b)" in a2["content"]
    conv = env.get(f"/api/conversations/{cid}").json()
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant", "user", "assistant"]
    assert conv["messages"][1]["meta"]["modele"] != conv["messages"][3]["meta"]["modele"]
    # retrait impossible tant que ce serveur fournit le modèle actif
    assert env.delete(f"/api/models/providers/{prov['id']}").status_code == 400
    env.post("/api/models/active", json={"provider": "ollama", "model": "ministral-3:3b"})
    assert env.delete(f"/api/models/providers/{prov['id']}").status_code == 200
    # le choix est conservé pour le prochain démarrage
    from docvault.db import Database
    from docvault.config import settings
    assert providers.get_active(Database(settings.db_path)) == {"provider": "ollama", "model": "ministral-3:3b"}


def test_refuses_unknown_models(env):
    assert env.post("/api/models/active", json={"provider": "integre", "model": "absent.gguf"}).status_code == 400
    assert env.post("/api/models/active", json={"provider": "ollama", "model": "inconnu:1b"}).status_code == 400
    assert env.post("/api/models/active", json={"provider": "lmstudio", "model": "x"}).status_code == 409
    assert env.post("/api/models/active", json={"provider": "nimporte", "model": "x"}).status_code == 404
    assert env.delete("/api/models/integre/..%2F..%2Fsecret.gguf").status_code in (400, 404)


def test_ollama_pull_and_delete(env):
    jid = env.post("/api/models/download", json={"provider": "ollama", "model": "gemma4:e2b"}).json()["job_id"]
    assert wait_job(env, jid)["status"] == "termine"
    names = [m["id"] for p in env.get("/api/models").json()["fournisseurs"] if p["id"] == "ollama" for m in p["installes"]]
    assert "gemma4:e2b" in names
    assert env.delete("/api/models/ollama/ministral-3:3b").status_code == 400      # modèle actif
    assert env.delete("/api/models/ollama/gemma4:e2b").status_code == 200
    assert env.post("/api/models/download", json={"provider": "ollama", "model": "nom invalide"}).status_code == 400


def test_builtin_download_resumes_and_verifies(env, monkeypatch, tmp_path):
    from docvault.config import settings
    content = os.urandom(3_000_000)
    entry = {"id": "test-mini", "nom": "Modèle de test", "repo": "test/mini", "fichier": "test-mini-Q4.gguf",
             "taille_go": 0.003, "sha256": hashlib.sha256(content).hexdigest(), "contexte": 4096,
             "parametres_md": 0.1, "actifs_md": 0.1, "licence": "Apache-2.0"}
    monkeypatch.setattr(catalog, "by_id", lambda cid: entry if cid == "test-mini" else None)
    handler = fake_hf(content)
    srv, url = serve(handler)
    monkeypatch.setattr(model_service, "HF_BASE", url)
    mdir = catalog.models_dir()
    (mdir / "test-mini-Q4.gguf.part").write_bytes(content[:1_000_000])     # téléchargement interrompu
    jid = env.post("/api/models/download", json={"catalogue": "test-mini"}).json()["job_id"]
    assert wait_job(env, jid)["status"] == "termine"
    assert handler.requests[-1] == "bytes=1000000-"
    assert (mdir / "test-mini-Q4.gguf").read_bytes() == content and not (mdir / "test-mini-Q4.gguf.part").exists()
    integre = [p for p in env.get("/api/models").json()["fournisseurs"] if p["id"] == "integre"][0]
    assert "test-mini-Q4.gguf" in [m["id"] for m in integre["installes"]]
    assert env.post("/api/models/download", json={"catalogue": "test-mini"}).status_code == 400     # déjà installé
    # empreinte fausse : fichier rejeté
    entry["sha256"] = "0" * 64
    (mdir / "test-mini-Q4.gguf").unlink()
    jid = env.post("/api/models/download", json={"catalogue": "test-mini"}).json()["job_id"]
    j = wait_job(env, jid)
    assert j["status"] == "erreur" and "corrompu" in j["message"]
    assert not (mdir / "test-mini-Q4.gguf").exists() and not (mdir / "test-mini-Q4.gguf.part").exists()
    srv.shutdown()


def test_builtin_delete(env):
    mdir = catalog.models_dir()
    (mdir / "autre-modele.gguf").write_bytes(b"GGUF")
    (mdir / "mmproj-autre.gguf").write_bytes(b"GGUF")           # fichiers annexes : pas des modèles
    ids = [m["id"] for p in env.get("/api/models").json()["fournisseurs"] if p["id"] == "integre" for m in p["installes"]]
    assert "autre-modele.gguf" in ids and "mmproj-autre.gguf" not in ids
    assert env.delete("/api/models/integre/autre-modele.gguf").status_code == 200
    assert not (mdir / "autre-modele.gguf").exists()


# ------------------------------------------------------------------ utilitaires

def make_pdf_bytes() -> bytes:
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as d:
        return Path(make_pdf(Path(d) / "c.pdf")).read_bytes()


def ask(c, cid, question, **extra):
    with c.stream("POST", f"/api/conversations/{cid}/ask", json={"question": question, **extra}) as r:
        lines = list(r.iter_lines())
    for i, line in enumerate(lines):
        if line == "event: final":
            return json.loads(lines[i + 1][5:])
    raise AssertionError(lines[-5:])


def test_abandoned_answer_releases_the_model():
    """Un lecteur qui abandonne une réponse (onglet fermé) ne doit pas bloquer les questions suivantes."""
    import threading as th
    started, finished = th.Event(), th.Event()

    def slow():
        started.set()
        for i in range(1000):
            time.sleep(0.01)
            yield f"mot{i} "
        finished.set()

    gen = providers._run_detached(slow, idle_timeout=0.5)
    assert next(gen).startswith("mot")
    del gen                                   # abandon sans lire la suite
    t0 = time.time()
    with llm.GEN_LOCK:                        # le verrou revient vite, sans attendre la fin de la génération
        pass
    assert time.time() - t0 < 5 and not finished.is_set()
    # une génération normale va jusqu'au bout et transmet les erreurs
    assert "".join(providers._run_detached(lambda: iter(["a", "b"]))) == "ab"

    def boom():
        yield "x"
        raise llm.LlmUnavailable("panne")
    with pytest.raises(llm.LlmUnavailable):
        list(providers._run_detached(boom))


def test_models_page_is_fast_even_with_a_hanging_provider(env):
    """Un logiciel qui ne répond pas ne doit ni bloquer la page ni la ralentir à chaque visite."""
    import socket
    hang = socket.socket()
    hang.bind(("127.0.0.1", 0))
    hang.listen(5)                            # accepte les connexions mais ne répond jamais
    url = f"http://127.0.0.1:{hang.getsockname()[1]}"
    prov = env.post("/api/models/providers", json={"nom": "Serveur figé", "url": url}).json()
    try:
        t0 = time.time()
        first = env.get("/api/models").json()
        first_s = time.time() - t0
        figé = [p for p in first["fournisseurs"] if p["id"] == prov["id"]][0]
        assert not figé["disponible"] and first_s < 3.0       # sondes en parallèle, délai court
        t0 = time.time()
        for _ in range(3):
            env.get("/api/models")
        assert (time.time() - t0) / 3 < 0.5                  # visites suivantes : inventaire en cache
    finally:
        env.delete(f"/api/models/providers/{prov['id']}")
        hang.close()
