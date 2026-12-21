"""Reconnaissance de caractères (OCR) locale avec OnnxTR (Apache 2.0).

Modèles (34 Mo, téléchargés par setup dans models/ocr) :
- détection : db_mobilenet_v3_large ;
- reconnaissance : crnn_mobilenet_v3_large (vocabulaire français : accents, €, ç…).

Produit un PDF « interrogeable » : une couche de texte invisible est posée exactement sur les mots
de l'image, ce qui permet la recherche, le copier-coller et l'analyse par l'IA.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np
import pypdfium2 as pdfium

from ..config import ROOT, settings
from ..pdf_ops import PdfOpError
from ..pdf_text import _LOCK as PDFIUM_LOCK
from .common import FONT, Box, ensure_fonts, merge_overlay, new_overlay, open_writer, save

DET = "onnxtr-db-mobilenet-v3-large"
RECO = "onnxtr-crnn-mobilenet-v3-large"
_pred = None
_pred_lock = threading.Lock()


def models_dir() -> Path:
    return Path(settings.ocr_dir) if settings.ocr_dir else ROOT / "models" / "ocr"


def available() -> bool:
    d = models_dir()
    return (d / DET / "model.onnx").exists() and (d / RECO / "model.onnx").exists()


def _predictor():
    global _pred
    with _pred_lock:
        if _pred is None:
            if not available():
                raise PdfOpError("Les modèles OCR ne sont pas installés. Relancez setup.cmd.")
            from onnxtr.models import crnn_mobilenet_v3_large, db_mobilenet_v3_large, ocr_predictor
            d = models_dir()
            _pred = ocr_predictor(det_arch=db_mobilenet_v3_large(str(d / DET / "model.onnx")),
                                  reco_arch=crnn_mobilenet_v3_large(str(d / RECO / "model.onnx")))
        return _pred


@dataclass
class Word:
    text: str
    x0: float   # coordonnées normalisées, origine en haut à gauche
    y0: float
    x1: float
    y1: float
    line: int = 0


@dataclass
class PageText:
    text: str
    words: list[Word]


def ocr_image(img) -> PageText:
    """OCR d'une image PIL : texte par lignes et mots positionnés."""
    pred = _predictor()
    with _pred_lock:
        res = pred([np.asarray(img.convert("RGB"))])
    lines_out, words = [], []
    ln = 0
    for block in res.pages[0].blocks:
        for line in block.lines:
            ln += 1
            lw = []
            for w in sorted(line.words, key=lambda w: w.geometry[0][0]):
                (x0, y0), (x1, y1) = w.geometry
                words.append(Word(w.value, float(x0), float(y0), float(x1), float(y1), ln))
                lw.append(w.value)
            lines_out.append(" ".join(lw))
        lines_out.append("")
    return PageText("\n".join(lines_out).strip(), words)


def render(path: Path, page_index: int, dpi: int = 200):
    with PDFIUM_LOCK:
        doc = pdfium.PdfDocument(str(path))
        try:
            page = doc[page_index]
            img = page.render(scale=dpi / 72).to_pil()
            page.close()
        finally:
            doc.close()
    return img


def ocr_pages(path: Path, pages: list[int], progress: Callable[[float, str], None] | None = None) -> dict[int, PageText]:
    out = {}
    for i, p in enumerate(pages):
        if progress:
            progress(i / max(len(pages), 1), f"Reconnaissance du texte, page {p}")
        out[p] = ocr_image(render(path, p - 1))
    return out


def _page_has_text(path: Path, index: int) -> bool:
    with PDFIUM_LOCK:
        doc = pdfium.PdfDocument(str(path))
        try:
            page = doc[index]
            tp = page.get_textpage()
            n = len(tp.get_text_bounded().strip())
            tp.close()
            page.close()
        finally:
            doc.close()
    return n >= 30


def make_searchable(src: Path, out: Path, *, only_without_text: bool = True,
                    progress: Callable[[float, str], None] | None = None) -> dict:
    """Ajoute une couche de texte invisible aux pages scannées."""
    ensure_fonts()
    writer = open_writer(src)
    # Le rendu doit correspondre à la page telle qu'enregistrée (rotation déjà reportée dans le contenu).
    tmp = out.with_suffix(".tmp.pdf")
    save(writer, tmp)
    n = len(writer.pages)
    targets = [i for i in range(n) if not (only_without_text and _page_has_text(tmp, i))]
    words_total = 0
    for k, i in enumerate(targets):
        if progress:
            progress(k / max(len(targets), 1), f"Reconnaissance du texte, page {i + 1} sur {n}")
        pt = ocr_image(render(tmp, i))
        page = writer.pages[i]
        box = Box(page)
        c, buf = new_overlay(page)
        for k_w, w in enumerate(pt.words):
            text = w.text.strip()
            if not text:
                continue
            nxt = pt.words[k_w + 1] if k_w + 1 < len(pt.words) else None
            same_line = nxt is not None and nxt.line == w.line and nxt.x0 > w.x0
            if same_line:
                text += " "               # espace réel entre les mots : recherche et copier-coller corrects
            x, y_top = box.pt(w.x0, w.y0)
            _, y_bot = box.pt(w.x1, w.y1)
            width = ((nxt.x0 if same_line else w.x1) - w.x0) * box.w
            height = max(1.0, y_top - y_bot)
            size = max(1.0, height * 0.82)
            natural = c.stringWidth(text, FONT, size) or 1.0
            t = c.beginText()
            t.setTextRenderMode(3)                       # texte invisible
            t.setFont(FONT, size)
            t.setHorizScale(max(10.0, min(400.0, 100.0 * width / natural)))
            t.setTextOrigin(x, y_bot + height * 0.18)
            t.textOut(text)
            c.drawText(t)
            words_total += 1
        merge_overlay(page, c, buf)
    save(writer, out)
    tmp.unlink(missing_ok=True)
    return {"pages_traitees": len(targets), "mots": words_total, "pages": n}
