"""Langue des réponses de l'IA.

L'interface envoie sa langue avec chaque question. Pour les langues que les petits modèles locaux rédigent
correctement (vérifié par des essais réels, voir docs/TESTS.md), la réponse est rédigée dans cette langue ;
pour les autres, elle reste en français et l'interface l'indique. Les citations [p. N] / [D1, p. N] ne
changent pas, quelle que soit la langue.
"""
from __future__ import annotations

# code -> (nom de la langue en français, phrase « absent » (un document), phrase « absent » (plusieurs), rédigée par l'IA ?)
LANGUES: dict[str, tuple[str, str, str, bool]] = {
    "fr": ("français", "Cette information n'apparaît pas dans le document.",
           "Cette information n'apparaît pas dans les documents.", True),
    "en": ("anglais", "This information does not appear in the document.",
           "This information does not appear in the documents.", True),
    "es": ("espagnol", "Esta información no aparece en el documento.",
           "Esta información no aparece en los documentos.", True),
    "pt": ("portugais", "Esta informação não aparece no documento.",
           "Esta informação não aparece nos documentos.", True),
    "de": ("allemand", "Diese Information steht nicht im Dokument.",
           "Diese Information steht nicht in den Dokumenten.", True),
    "it": ("italien", "Questa informazione non compare nel documento.",
           "Questa informazione non compare nei documenti.", True),
    "ar": ("arabe", "هذه المعلومة غير موجودة في المستند.", "هذه المعلومة غير موجودة في المستندات.", True),
    "zh": ("chinois simplifié", "文档中没有这条信息。", "这些文档中没有这条信息。", True),
    "hi": ("hindi", "यह जानकारी दस्तावेज़ में नहीं है।", "यह जानकारी दस्तावेज़ों में नहीं है।", True),
    "sw": ("swahili", "Taarifa hii haipo kwenye hati.", "Taarifa hii haipo kwenye hati hizi.", True),
    "ha": ("haoussa", "Wannan bayanin ba ya cikin takardar.", "Wannan bayanin ba ya cikin takardun.", False),
    "yo": ("yoruba", "Ìsọfúnni yìí kò sí nínú ìwé náà.", "Ìsọfúnni yìí kò sí nínú àwọn ìwé náà.", False),
    "am": ("amharique", "ይህ መረጃ በሰነዱ ውስጥ የለም።", "ይህ መረጃ በሰነዶቹ ውስጥ የለም።", False),
    "zu": ("zoulou", "Lolu lwazi aluvezi kulo mbhalo.", "Lolu lwazi aluvezi kule mibhalo.", False),
    "bm": ("bambara", "", "", False),
    "wo": ("wolof", "", "", False),
    "son": ("songhay", "", "", False),
    "ln": ("lingala", "", "", False),
}


def answer_lang(code: str | None) -> str:
    """Langue dans laquelle l'IA rédigera : celle demandée si elle la maîtrise, sinon le français."""
    if code in LANGUES and LANGUES[code][3]:
        return code
    return "fr"


def instruction(code: str, multi: bool = False) -> str:
    """Consigne ajoutée à la fin du message système (rien pour le français : comportement habituel)."""
    if code == "fr":
        return ""
    nom, absent, absent_multi, _ = LANGUES[code]
    phrase = absent_multi if multi else absent
    return (f"\n\nLangue de la réponse : rédige toute ta réponse en {nom}, même si les extraits sont en français. "
            "Garde les citations exactement au format indiqué ([p. N]" + (" ou [D1, p. N]" if multi else "") + ") "
            "et recopie les nombres tels qu'ils sont écrits dans les extraits (mêmes chiffres, mêmes espaces). "
            f"Si l'information est absente, écris exactement : « {phrase} »")


NATIFS = {"en": "English", "es": "español", "pt": "português", "de": "Deutsch", "it": "italiano", "ar": "العربية",
          "zh": "中文", "hi": "हिन्दी", "sw": "Kiswahili", "ha": "Hausa", "yo": "Yorùbá", "am": "አማርኛ", "zu": "isiZulu",
          "bm": "bamanankan", "wo": "wolof", "son": "koyraboro senni", "ln": "lingála"}


def user_hint(code: str) -> str:
    """Rappel placé à la fin de la question : les petits modèles suivent mieux une consigne proche de la fin."""
    if code == "fr":
        return ""
    return f"\n\n(Réponds en {LANGUES[code][0]} — {NATIFS[code]}.)"


def absent_phrases() -> list[str]:
    """Toutes les formulations de « absent », pour reconnaître une réponse « absente » quelle que soit la langue."""
    out = []
    for _, a, b, _ in LANGUES.values():
        out += [x for x in (a, b) if x]
    return out


# ---------- Contrôle a posteriori : l'IA a-t-elle vraiment répondu dans la langue demandée ? ----------
# Les petits modèles ignorent parfois la consigne (essais réels : Ministral 3 3B répond souvent en français).
# On le détecte pour l'indiquer à l'utilisateur au lieu de prétendre le contraire.
import re as _re

_SCRIPTS = {"ar": r"[\u0600-\u06ff]", "zh": r"[\u4e00-\u9fff]", "hi": r"[\u0900-\u097f]", "am": r"[\u1200-\u137f]"}
_MOTS = {
    "fr": "le la les des du un une et est sont dans pour sur avec qui que pas ce cette au aux par",
    "en": "the and is are of to in for with that this on by be as at from it an",
    "es": "el la los las de del y es son en para con que por una un se lo al",
    "pt": "o a os as de do da e é são em para com que por uma um no na ao",
    "de": "der die das und ist sind in für mit von den dem nicht ein eine zu auf des",
    "it": "il lo la gli le di del e è sono in per con che una un non al della",
    "sw": "na ya wa ni kwa za la cha katika hii kuwa ambayo hati jumla",
}
_MOTS_SET = {k: set(v.split()) for k, v in _MOTS.items()}


def detect(text: str) -> str | None:
    """Langue principale d'une réponse (parmi celles que l'IA peut rédiger), ou None si on ne sait pas."""
    body = _re.sub(r"\[[^\]]*\]", " ", text)
    letters = len(_re.findall(r"\w", body))
    if letters < 20:
        return None
    for code, pat in _SCRIPTS.items():
        if len(_re.findall(pat, body)) > 0.3 * letters:
            return code
    words = _re.findall(r"[a-zà-ÿ]+", body.lower())
    if len(words) < 6:
        return None
    scores = {k: sum(w in s for w in words) for k, s in _MOTS_SET.items()}
    # lettres propres à une langue (« demandé », « año », « não », « für »)
    low = body.lower()
    for k, pat in (("fr", r"[éèêàùçœ]"), ("es", r"[ñ¿¡áíóú]"), ("pt", r"[ãõâ]"), ("de", r"[äöüß]")):
        scores[k] += min(3, len(_re.findall(pat, low)))
    best = max(scores, key=scores.get)
    return best if scores[best] >= 2 else None


def check_lang(text: str, wanted: str) -> str:
    """Langue effective de la réponse : celle demandée, sauf si la réponse est manifestement en français."""
    if wanted == "fr":
        return "fr"
    got = detect(text)
    return "fr" if got == "fr" else wanted
