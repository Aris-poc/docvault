"""Extraction de texte, rendu des pages et validation des fichiers (pypdfium2, licence Apache/BSD).

pypdfium2 n'exécute jamais le JavaScript contenu dans un PDF.
"""
from __future__ import annotations

import hashlib
import re
import threading
from pathlib import Path

import pypdfium2 as pdfium

# PDFium n'est pas sûr en accès concurrent : un verrou global protège tous les appels.
_LOCK = threading.Lock()


class InvalidPdf(ValueError):
    pass


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def validate(path: Path, max_pages: int) -> int:
    """Vérifie que le fichier est un vrai PDF lisible. Retourne le nombre de pages."""
    with open(path, "rb") as f:
        head = f.read(1024)
    if b"%PDF-" not in head:
        raise InvalidPdf("Ce fichier n'est pas un PDF (signature %PDF absente).")
    try:
        with _LOCK:
            doc = pdfium.PdfDocument(str(path))
            n = len(doc)
            doc.close()
    except pdfium.PdfiumError as e:
        msg = str(e).lower()
        if "password" in msg:
            raise InvalidPdf("Ce PDF est protégé par un mot de passe. Le déverrouillage arrive au lot 3.")
        raise InvalidPdf("Ce PDF est endommagé ou illisible.")
    if n == 0:
        raise InvalidPdf("Ce PDF ne contient aucune page.")
    if n > max_pages:
        raise InvalidPdf(f"Ce PDF a {n} pages ; la limite est de {max_pages}.")
    return n


_WS = re.compile(r"[ \t\u00a0]+")
_HYPHEN = re.compile(r"(\w)-\n(\w)")


def clean_text(t: str) -> str:
    t = t.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    t = _HYPHEN.sub(r"\1\2", t)               # recolle les mots coupés en fin de ligne
    t = "\n".join(_WS.sub(" ", line).strip() for line in t.split("\n"))
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def extract_pages(path: Path, on_page=None) -> list[str]:
    """Texte de chaque page (index 0 = page 1).

    Le verrou PDFium est pris page par page : pendant l'extraction d'un très gros document, l'affichage
    des pages et l'analyse des autres documents continuent. on_page(i, total) permet de suivre et d'annuler.
    """
    out = []
    with _LOCK:
        doc = pdfium.PdfDocument(str(path))
        total = len(doc)
    try:
        for i in range(total):
            with _LOCK:
                page = doc[i]
                tp = page.get_textpage()
                raw = tp.get_text_bounded()
                tp.close()
                page.close()
            out.append(clean_text(raw))
            if on_page and (i % 25 == 0 or i == total - 1):
                on_page(i + 1, total)
    finally:
        with _LOCK:
            doc.close()
    return out


def render_page(path: Path, page_no: int, width: int, out: Path) -> Path:
    """Rend la page (base 1) en PNG à la largeur demandée, avec cache disque."""
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        doc = pdfium.PdfDocument(str(path))
        try:
            if page_no < 1 or page_no > len(doc):
                raise InvalidPdf("Page inexistante.")
            page = doc[page_no - 1]
            w, _h = page.get_size()
            scale = max(0.1, min(4.0, width / w))
            img = page.render(scale=scale).to_pil()
            page.close()
        finally:
            doc.close()
    tmp = out.with_suffix(".tmp")
    img.save(tmp, format="PNG")
    tmp.replace(out)
    return out
