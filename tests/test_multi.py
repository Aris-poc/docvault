"""Questions sur plusieurs documents : conversation, recherche dans chaque document, citations [D1, p. N]
vérifiées, étiquettes stables, suppression d'un document, export."""
import os
import re
import time

import pytest

os.environ.setdefault("DOCVAULT_DATA_DIR", "/tmp/docvault-test-api")

from docvault import llm, rag  # noqa: E402
from fixtures import make_pdf  # noqa: E402
from test_api import client, upload  # noqa: E402,F401
from test_models import ask  # noqa: E402

DEVIS = [
    ("DEVIS DE RENOVATION DE CUISINE", [
        "Devis numéro 2026-118 établi pour Camille Exemple. Document fictif utilisé pour les tests.",
        "Fourniture et pose des meubles : 7 400 euros hors taxes.",
        "Total toutes taxes comprises : 11 033 euros. Acompte de 30 % à la signature.",
    ]),
    ("Conditions", ["Devis valable jusqu'au 31 janvier 2027. Début des travaux le 15 mars 2027."]),
]


def multi_fake(messages, max_tokens=900, temperature=0.2, background=False):
    """Faux modèle : cite un passage de chaque document présent dans les extraits, plus une citation inventée."""
    user = messages[-1]["content"]
    found = re.findall(r'<extrait n="\d+" doc="(D\d+)" page="(\d+)"', user)
    seen = {}
    for d, p in found:
        seen.setdefault(d, p)
    parts = [f"Le document {d} en parle [{d} p.{p}]." for d, p in seen.items()]
    parts.append("Une source inventée [D9, p. 99].")
    parts.append("Un montant calculé de 59 533 euros [D1, p. 1].")
    for piece in parts:
        yield piece + "\n"


def wait_ready(c, did, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        if c.get(f"/api/documents/{did}").json()["status"] == "pret":
            return
        time.sleep(0.1)
    raise AssertionError("document non prêt")


@pytest.fixture
def two_docs(client, tmp_path):  # noqa: F811
    a = upload(client, make_pdf(tmp_path / "contrat_multi.pdf"), analyze=True)
    b = upload(client, make_pdf(tmp_path / "devis_multi.pdf", sections=DEVIS), analyze=True)
    wait_ready(client, a["id"])
    wait_ready(client, b["id"])
    return a, b


def test_multi_conversation_cites_each_document(client, two_docs, monkeypatch):  # noqa: F811
    a, b = two_docs
    monkeypatch.setattr(llm, "chat_stream", multi_fake)
    conv = client.post("/api/conversations", json={"doc_ids": [a["id"], b["id"]]}).json()
    assert conv["multi"] and [d["label"] for d in conv["documents"]] == ["D1", "D2"]
    r = ask(client, conv["id"], "Quels montants figurent dans le contrat et dans le devis ?")
    meta = r["meta"]
    assert {s["doc"] for s in meta["sources"]} == {"D1", "D2"}          # passages des deux documents
    assert meta["documents_cites"] == ["D1", "D2"]
    assert "[D1, p." in r["content"] and "[D2, p." in r["content"]       # citations normalisées
    assert "D9" not in r["content"] and any("D9" in x for x in meta["pages_invalides"])
    assert "59 533" in meta["chiffres_non_trouves"]
    # liste des conversations multi-documents
    lst = client.get("/api/conversations").json()
    assert any(c["id"] == conv["id"] and len(c["documents"]) == 2 for c in lst)
    # export : étiquettes remplacées par les noms
    md = client.get(f"/api/conversations/{conv['id']}/export").text
    assert "contrat_multi.pdf, p." in md and "D1 : contrat_multi.pdf" in md


def test_labels_stay_stable_and_deletion(client, two_docs, tmp_path, monkeypatch):  # noqa: F811
    a, b = two_docs
    monkeypatch.setattr(llm, "chat_stream", multi_fake)
    conv = client.post("/api/conversations", json={"doc_ids": [a["id"], b["id"]]}).json()
    c3 = upload(client, make_pdf(tmp_path / "troisieme.pdf", sections=DEVIS[:1] + [("Annexe", ["Annexe unique du dossier de test."])]),
                analyze=True)
    wait_ready(client, c3["id"])
    # on retire D1 et on ajoute un document : D2 garde son étiquette, le nouveau devient D3
    conv = client.put(f"/api/conversations/{conv['id']}/documents", json={"doc_ids": [b["id"], c3["id"]]}).json()
    assert {d["id"]: d["label"] for d in conv["documents"]} == {b["id"]: "D2", c3["id"]: "D3"}
    assert client.post("/api/conversations", json={"doc_ids": []}).status_code == 400
    assert client.post("/api/conversations", json={"doc_ids": ["inconnu"]}).status_code == 404
    # supprimer un document garde la conversation avec les autres ; sans document, elle disparaît
    client.delete(f"/api/documents/{b['id']}")
    assert [d["label"] for d in client.get(f"/api/conversations/{conv['id']}").json()["documents"]] == ["D3"]
    client.delete(f"/api/documents/{c3['id']}")
    assert client.get(f"/api/conversations/{conv['id']}").status_code == 404


def test_summary_question_returns_each_document_summary(client, two_docs):  # noqa: F811
    a, b = two_docs
    conv = client.post("/api/conversations", json={"doc_ids": [a["id"], b["id"]]}).json()
    end = time.time() + 20                       # fiches automatiques
    while time.time() < end and not all(
            any(s["summary"] for s in client.get(f"/api/documents/{d['id']}/summaries").json() if s["kind"] == "fiche")
            for d in (a, b)):
        time.sleep(0.2)
    r = ask(client, conv["id"], "Résume-moi l'ensemble de ces documents")
    assert r["meta"]["mode"] == "resume" and "### D1" in r["content"] and "### D2" in r["content"]


def test_citation_helpers():
    assert rag.normalize_citations_multi("a (D2 p.1) b [Doc 1, page 4] c [D1, p. 3 ; D2, p. 1]") == \
        "a [D2, p. 1] b [D1, p. 4] c [D1, p. 3] [D2, p. 1]"
    allowed = {("D1", 3), ("D2", 1)}
    ch = rag.check_answer_multi("x [p. 1] y [p. 7] z [D1, p. 3-4]", allowed, [])
    assert ch.text.startswith("x [D2, p. 1] y") and "[D1, p. 3]" in ch.text     # [p. 1] rattachée au seul D2
    assert "p. 7 (document non précisé)" in ch.invalid and "D1 p. 4" in ch.invalid
    g = rag.ground_multi("Le prix est de 48 500 euros [D1, p. 1].",
                         {"D1": {1: "Préambule sans chiffre.", 2: "Le prix est de 48 500 euros hors taxes."},
                          "D2": {1: "Devis de 11 033 euros."}})
    assert g.corrections == [{"doc": "D1", "de": 1, "vers": 2}] and "[D1, p. 2]" in g.text
