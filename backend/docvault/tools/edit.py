"""Édition de PDF.

Les éléments viennent de l'éditeur visuel, en coordonnées normalisées (0 à 1, origine en haut à gauche
de la page affichée) :

- contenu ajouté à la page (aplati) : text, image, rect, ellipse, line, arrow, whiteout (masquage) ;
- annotations PDF standard (modifiables dans tout lecteur) : highlight, underline, strike, comment.

Opérations sur l'ensemble du document : numéros de page, en-tête et pied de page, recadrage.
"""
from __future__ import annotations

import base64
import io
import math
from datetime import datetime
from pathlib import Path

from pypdf.generic import (ArrayObject, BooleanObject, DictionaryObject, FloatObject, NameObject, NumberObject,
                           RectangleObject, TextStringObject)

from ..pdf_ops import PdfOpError, parse_pages
from .common import FONT, FONT_BOLD, Box, color, fit_text, merge_overlay, new_overlay, open_writer, rgb01, save

DRAW_TYPES = {"text", "image", "rect", "ellipse", "line", "arrow", "whiteout"}
ANNOT_TYPES = {"highlight", "underline", "strike", "comment"}
MAX_ELEMENTS = 2000


def _f(v, default=0.0, lo=-0.5, hi=1.5) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return default
    if math.isnan(x):
        return default
    return max(lo, min(hi, x))


def _image_reader(data_url: str):
    from reportlab.lib.utils import ImageReader
    if not isinstance(data_url, str) or not data_url.startswith("data:image/"):
        raise PdfOpError("Image invalide.")
    raw = base64.b64decode(data_url.split(",", 1)[1])
    if len(raw) > 8 * 1024 * 1024:
        raise PdfOpError("Image trop lourde (8 Mo maximum).")
    return ImageReader(io.BytesIO(raw))


def _draw(c, box: Box, el: dict) -> None:
    t = el["type"]
    opacity = _f(el.get("opacity", 1), 1, 0, 1)
    if t in ("text",):
        size = _f(el.get("size", 12), 12, 4, 200)
        font = FONT_BOLD if el.get("bold") else FONT
        c.setFont(font, size)
        c.setFillColor(color(el.get("color") or "#111111", opacity))
        x, ytop = box.pt(_f(el.get("x")), _f(el.get("y")))
        lines = fit_text(str(el.get("text", ""))).split("\n")
        for i, line in enumerate(lines):
            c.drawString(x, ytop - size * (1.0 + 1.2 * i), line)     # même position que l'aperçu de l'éditeur
    elif t == "image":
        x, y, w, h = box.rect(_f(el.get("x")), _f(el.get("y")), _f(el.get("w"), 0.2, 0.001), _f(el.get("h"), 0.1, 0.001))
        c.saveState()
        if opacity < 1:
            c.setFillAlpha(opacity)
        c.drawImage(_image_reader(el.get("data", "")), x, y, w, h, mask="auto")
        c.restoreState()
    elif t in ("rect", "ellipse", "whiteout"):
        x, y, w, h = box.rect(_f(el.get("x")), _f(el.get("y")), _f(el.get("w"), 0.1, 0), _f(el.get("h"), 0.1, 0))
        if t == "whiteout":
            fill, stroke, lw = color("#ffffff"), None, 0
        else:
            fill = color(el.get("fill"), opacity) if el.get("fill") else None
            stroke = color(el.get("stroke") or "#c8102e", opacity)
            lw = _f(el.get("width", 2), 2, 0, 40)
        if fill:
            c.setFillColor(fill)
        if stroke:
            c.setStrokeColor(stroke)
            c.setLineWidth(lw)
        if t == "ellipse":
            c.ellipse(x, y, x + w, y + h, stroke=1 if stroke else 0, fill=1 if fill else 0)
        else:
            c.rect(x, y, w, h, stroke=1 if stroke else 0, fill=1 if fill else 0)
    elif t in ("line", "arrow"):
        x1, y1 = box.pt(_f(el.get("x1")), _f(el.get("y1")))
        x2, y2 = box.pt(_f(el.get("x2")), _f(el.get("y2")))
        lw = _f(el.get("width", 2), 2, 0.2, 40)
        col = color(el.get("stroke") or "#c8102e", opacity)
        c.setStrokeColor(col)
        c.setFillColor(col)
        c.setLineWidth(lw)
        c.setLineCap(1)
        c.line(x1, y1, x2, y2)
        if t == "arrow":
            ang = math.atan2(y2 - y1, x2 - x1)
            L = max(8.0, lw * 4)
            p = c.beginPath()
            p.moveTo(x2, y2)
            p.lineTo(x2 - L * math.cos(ang - 0.45), y2 - L * math.sin(ang - 0.45))
            p.lineTo(x2 - L * math.cos(ang + 0.45), y2 - L * math.sin(ang + 0.45))
            p.close()
            c.drawPath(p, stroke=0, fill=1)


def _annotation(box: Box, el: dict) -> DictionaryObject:
    t = el["type"]
    now = datetime.now().strftime("D:%Y%m%d%H%M%S")
    if t == "comment":
        x, y = box.pt(_f(el.get("x")), _f(el.get("y")))
        a = DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Text"),
            NameObject("/Rect"): RectangleObject([x, y - 20, x + 20, y]),
            NameObject("/Contents"): TextStringObject(fit_text(str(el.get("text", "")), 5000)),
            NameObject("/T"): TextStringObject(str(el.get("author") or "DocVault")[:80]),
            NameObject("/Name"): NameObject("/Comment"), NameObject("/Open"): BooleanObject(False),
            NameObject("/C"): ArrayObject([FloatObject(v) for v in rgb01(el.get("color") or "#f5c400")]),
            NameObject("/F"): NumberObject(4), NameObject("/M"): TextStringObject(now),
        })
        return a
    x, y, w, h = box.rect(_f(el.get("x")), _f(el.get("y")), _f(el.get("w"), 0.1, 0), _f(el.get("h"), 0.02, 0))
    sub = {"highlight": "/Highlight", "underline": "/Underline", "strike": "/StrikeOut"}[t]
    default = {"highlight": "#ffe14d", "underline": "#1f6feb", "strike": "#c8102e"}[t]
    quad = [x, y + h, x + w, y + h, x, y, x + w, y]
    a = DictionaryObject({
        NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject(sub),
        NameObject("/Rect"): RectangleObject([x, y, x + w, y + h]),
        NameObject("/QuadPoints"): ArrayObject([FloatObject(v) for v in quad]),
        NameObject("/C"): ArrayObject([FloatObject(v) for v in rgb01(el.get("color") or default)]),
        NameObject("/F"): NumberObject(4), NameObject("/M"): TextStringObject(now),
        NameObject("/T"): TextStringObject(str(el.get("author") or "DocVault")[:80]),
    })
    if el.get("text"):
        a[NameObject("/Contents")] = TextStringObject(fit_text(str(el["text"]), 5000))
    if t == "highlight":
        a[NameObject("/CA")] = FloatObject(0.45)
    return a


POS = {"bas-centre": ("c", "b"), "bas-droite": ("r", "b"), "bas-gauche": ("l", "b"),
       "haut-centre": ("c", "t"), "haut-droite": ("r", "t"), "haut-gauche": ("l", "t")}


def _place(c, box: Box, text: str, position: str, size: float, margin_mm: float) -> None:
    h, v = POS.get(position, ("c", "b"))
    m = margin_mm * 72 / 25.4
    y = box.y0 + m if v == "b" else box.y1 - m - size
    if h == "c":
        c.drawCentredString(box.x0 + box.w / 2, y, text)
    elif h == "r":
        c.drawRightString(box.x1 - m, y, text)
    else:
        c.drawString(box.x0 + m, y, text)


def _fill(template: str, page: int, total: int, title: str) -> str:
    return (template.replace("{page}", str(page)).replace("{total}", str(total))
            .replace("{date}", datetime.now().strftime("%d/%m/%Y")).replace("{titre}", title))


def apply(src: Path, out: Path, *, elements: list[dict] | None = None, page_numbers: dict | None = None,
          header_footer: dict | None = None, crop: dict | None = None, title: str = "") -> dict:
    elements = elements or []
    if len(elements) > MAX_ELEMENTS:
        raise PdfOpError("Trop d'éléments en une fois.")
    w = open_writer(src)
    n = len(w.pages)
    by_page: dict[int, list[dict]] = {}
    for el in elements:
        if el.get("type") not in DRAW_TYPES | ANNOT_TYPES:
            raise PdfOpError(f"Élément inconnu : {el.get('type')}")
        p = int(el.get("page", 1))
        if not 1 <= p <= n:
            raise PdfOpError(f"La page {p} n'existe pas.")
        by_page.setdefault(p, []).append(el)

    pn_pages = set()
    if page_numbers:
        spec = page_numbers.get("pages") or ""
        pn_pages = set(parse_pages(spec, n)) if spec.strip() else set(range(1, n + 1))
    hf_pages = set()
    if header_footer and (header_footer.get("header") or header_footer.get("footer")):
        spec = header_footer.get("pages") or ""
        hf_pages = set(parse_pages(spec, n)) if spec.strip() else set(range(1, n + 1))

    counts = {"elements": 0, "annotations": 0}
    for i, page in enumerate(w.pages, start=1):
        box = Box(page)
        draws = [e for e in by_page.get(i, []) if e["type"] in DRAW_TYPES]
        annots = [e for e in by_page.get(i, []) if e["type"] in ANNOT_TYPES]
        if draws or i in pn_pages or i in hf_pages:
            c, buf = new_overlay(page)
            # les masquages (rectangles blancs) passent en premier, le reste par-dessus
            for el in sorted(draws, key=lambda e: e["type"] != "whiteout"):
                _draw(c, box, el)
                counts["elements"] += 1
            if i in pn_pages:
                pn = page_numbers
                size = _f(pn.get("size", 10), 10, 5, 40)
                c.setFont(FONT, size)
                c.setFillColor(color(pn.get("color") or "#333333"))
                start = int(pn.get("start", 1))
                num = start + sorted(pn_pages).index(i)
                total = start + len(pn_pages) - 1
                _place(c, box, _fill(pn.get("format") or "{page}", num, total, title),
                       pn.get("position", "bas-centre"), size, _f(pn.get("margin_mm", 10), 10, 2, 50))
            if i in hf_pages:
                hf = header_footer
                size = _f(hf.get("size", 9), 9, 5, 30)
                c.setFont(FONT, size)
                c.setFillColor(color(hf.get("color") or "#555555"))
                mm = _f(hf.get("margin_mm", 8), 8, 2, 50)
                if hf.get("header"):
                    _place(c, box, _fill(hf["header"], i, n, title)[:200], "haut-" + hf.get("align", "centre"), size, mm)
                if hf.get("footer"):
                    _place(c, box, _fill(hf["footer"], i, n, title)[:200], "bas-" + hf.get("align", "centre"), size, mm)
            merge_overlay(page, c, buf)
        for el in annots:
            if "/Annots" not in page:
                page[NameObject("/Annots")] = ArrayObject()
            ref = w._add_object(_annotation(box, el))
            page["/Annots"].append(ref)
            counts["annotations"] += 1

    cropped = 0
    if crop:
        spec = crop.get("pages") or ""
        targets = set(parse_pages(spec, n)) if spec.strip() else set(range(1, n + 1))
        x, y, cw, ch = (_f(crop.get(k), d, 0, 1) for k, d in (("x", 0), ("y", 0), ("w", 1), ("h", 1)))
        if cw < 0.05 or ch < 0.05:
            raise PdfOpError("Zone de recadrage trop petite.")
        for i, page in enumerate(w.pages, start=1):
            if i in targets:
                box = Box(page)
                rx, ry, rw, rh = box.rect(x, y, cw, ch)
                r = RectangleObject([rx, ry, rx + rw, ry + rh])
                page.cropbox = r
                page.trimbox = r
                cropped += 1
    save(w, out)
    return {**counts, "numeros": len(pn_pages), "entetes": len(hf_pages), "recadrees": cropped}


def pages_info(src: Path) -> list[dict]:
    """Taille affichée (en points) de chaque page, pour l'éditeur."""
    from pypdf import PdfReader
    r = PdfReader(str(src))
    out = []
    for p in r.pages:
        cb = p.cropbox
        w, h = float(cb.width), float(cb.height)
        if p.rotation % 180 == 90:
            w, h = h, w
        out.append({"w": round(w, 2), "h": round(h, 2)})
    return out
