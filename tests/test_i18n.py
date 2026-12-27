"""Traductions de l'interface et langue des réponses de l'IA."""
import json
import re
from pathlib import Path

from docvault import langues, llm, rag
from test_api import client, upload  # noqa: F401
from test_models import ask
from test_multi import wait_ready
from fixtures import make_pdf

ROOT = Path(__file__).resolve().parents[1]
LOCALES = ROOT / "frontend" / "src" / "i18n" / "locales"
SRC = ROOT / "frontend" / "src"
PH = re.compile(r"\{\w+\}")


def used_keys(skip: tuple[str, ...] = ()) -> set[str]:
    """Textes passés à t(), tn(), tk() ou tj() dans le code de l'interface (chaînes littérales)."""
    keys = set()
    lit = r'"((?:[^"\\]|\\.)*)"'
    for f in SRC.rglob("*.ts*"):
        if "i18n" in f.parts or f.name in skip:   # module de traduction (exemples en commentaire)
            continue
        s = f.read_text(encoding="utf-8")
        for m in re.finditer(r"\b(?:t|tk|tj)\(\s*" + lit, s):
            keys.add(json.loads('"' + m.group(1) + '"'))
        for m in re.finditer(r"\btn\([^,]+,\s*" + lit + r",\s*" + lit, s):
            keys.add(json.loads('"' + m.group(1) + '"'))
            keys.add(json.loads('"' + m.group(2) + '"'))
    return keys


def test_locales_keep_variables_and_cover_the_interface():
    files = sorted(LOCALES.glob("*.json"))
    assert {f.stem for f in files} >= {"en", "es", "pt", "de", "it", "ar", "zh", "hi", "sw", "ha", "yo", "am",
                                         "zu", "bm", "wo", "son", "ln"}
    keys = used_keys()
    assert len(keys) > 700
    en = json.loads((LOCALES / "en.json").read_text(encoding="utf-8"))
    assert not keys - set(en), sorted(keys - set(en))[:10]          # l'anglais couvre toute l'interface
    for f in files:
        d = json.loads(f.read_text(encoding="utf-8"))
        for k, v in d.items():
            assert sorted(PH.findall(k)) == sorted(PH.findall(v)), (f.stem, k, v)   # {variables} conservées
            assert v.strip(), (f.stem, k)
        if f.stem not in ("en", "son"):          # complètes, sauf la page technique Architecture (anglais seulement)
            missing = {k for k in used_keys(skip=("Architecture.tsx", "ArchFlow.tsx")) if k not in d}
            assert not missing, (f.stem, sorted(missing)[:5])


def test_answer_language_rules():
    assert langues.answer_lang("es") == "es" and langues.answer_lang("sw") == "sw"
    assert langues.answer_lang("wo") == "fr" and langues.answer_lang("xx") == "fr" and langues.answer_lang(None) == "fr"
    msgs = rag.build_messages("Quel est le prix ?", [], None, "doc.pdf", lang="en")
    assert "anglais" in msgs[0]["content"] and msgs[-1]["content"].endswith("English.)")
    assert "Réponds en" not in rag.build_messages("Quel est le prix ?", [], None, "doc.pdf")[-1]["content"]
    # « absent » reconnu dans toutes les langues rédigées
    assert rag.check_answer("This information does not appear in the document.", []).absent
    assert rag.check_answer("هذه المعلومة غير موجودة في المستند.", []).absent
    # contrôle a posteriori de la langue réellement utilisée
    assert langues.check_lang("Montant total TTC : 11 033 euros [p. 1]. Acompte demandé : 30 % du devis [p. 1].", "es") == "fr"
    assert langues.check_lang("El total del presupuesto es de 11 033 euros [p. 1] y el anticipo es del 30 %.", "es") == "es"
    # séparateur anglais des milliers accepté par le contrôle des chiffres
    assert rag.ground("The total is 11,033 euros [p. 1].", {1: "Total TTC : 11 033 euros."}).unfound_numbers == []


def test_question_in_another_language(client, tmp_path, monkeypatch):  # noqa: F811
    d = upload(client, make_pdf(tmp_path / "lang.pdf"), analyze=True)
    wait_ready(client, d["id"])
    seen = {}

    def fake(messages, max_tokens=900, temperature=0.2, background=False):
        seen["system"], seen["user"] = messages[0]["content"], messages[-1]["content"]
        page = re.search(r'page="(\d+)"', messages[-1]["content"]).group(1)
        if "espagnol" in messages[0]["content"]:
            yield f"El precio es de 48 500 euros y el contrato lo firma el cliente [p. {page}]."
        else:                                   # modèle qui ignore la consigne
            yield f"Le prix est de 48 500 euros et le contrat est signé par le client [p. {page}]."

    monkeypatch.setattr(llm, "chat_stream", fake)
    conv = client.post(f"/api/documents/{d['id']}/conversations", json={}).json()
    r = ask(client, conv["id"], "Quel est le prix du contrat ?", langue="es")
    assert "espagnol" in seen["system"] and r["meta"]["langue"] == "es" and "langue_demandee" not in r["meta"]
    r = ask(client, conv["id"], "Quel est le prix du contrat ?", langue="wo")       # wolof : réponse en français, signalée
    assert "Réponds en" not in seen["user"] and r["meta"]["langue"] == "fr" and r["meta"]["langue_demandee"] == "wo"
