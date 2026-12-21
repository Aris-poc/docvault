"""Outils communs : police embarquée, couleurs, calques dessinés avec reportlab et fusionnés avec pypdf."""
from __future__ import annotations

import io
import re
from pathlib import Path

from pypdf import PageObject, PdfReader, PdfWriter
from reportlab.lib.colors import Color
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from ..pdf_ops import PdfOpError

# Police Bitstream Vera, fournie avec reportlab : couvre le français (accents, €, guillemets).
_FONTS_READY = False
FONT, FONT_BOLD = "DocVault-Vera", "DocVault-Vera-Bold"


def ensure_fonts() -> None:
    global _FONTS_READY
    if _FONTS_READY:
        return
    pdfmetrics.registerFont(TTFont(FONT, "Vera.ttf"))
    pdfmetrics.registerFont(TTFont(FONT_BOLD, "VeraBd.ttf"))
    _FONTS_READY = True


def color(hexa: str | None, alpha: float = 1.0) -> Color | None:
    if not hexa:
        return None
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", hexa.strip())
    if not m:
        raise PdfOpError(f"Couleur invalide : {hexa}")
    v = int(m.group(1), 16)
    return Color(((v >> 16) & 255) / 255, ((v >> 8) & 255) / 255, (v & 255) / 255, alpha=max(0.0, min(1.0, alpha)))


def rgb01(hexa: str) -> list[float]:
    c = color(hexa)
    return [c.red, c.green, c.blue]


def open_writer(src: Path) -> PdfWriter:
    r = PdfReader(str(src))
    if r.is_encrypted:
        raise PdfOpError("Ce PDF est protégé par un mot de passe : déverrouillez-le d'abord (outil « Déverrouiller »).")
    w = PdfWriter(clone_from=r)
    # Les rotations sont reportées dans le contenu : les coordonnées affichées et réelles coïncident.
    for page in w.pages:
        if page.rotation % 360:
            page.transfer_rotation_to_content()
    return w


class Box:
    """Zone visible d'une page (CropBox), avec conversion des coordonnées normalisées de l'écran.

    L'interface exprime les positions entre 0 et 1, origine en haut à gauche de la page affichée.
    """

    def __init__(self, page: PageObject):
        cb = page.cropbox
        self.x0, self.y0 = float(cb.left), float(cb.bottom)
        self.x1, self.y1 = float(cb.right), float(cb.top)
        self.w, self.h = self.x1 - self.x0, self.y1 - self.y0

    def pt(self, nx: float, ny: float) -> tuple[float, float]:
        return self.x0 + nx * self.w, self.y1 - ny * self.h

    def rect(self, nx: float, ny: float, nw: float, nh: float) -> tuple[float, float, float, float]:
        """Rectangle (x, y bas, largeur, hauteur) en points PDF."""
        x, ytop = self.pt(nx, ny)
        return x, ytop - nh * self.h, nw * self.w, nh * self.h


def new_overlay(page: PageObject) -> tuple[canvas.Canvas, io.BytesIO]:
    ensure_fonts()
    mb = page.mediabox
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(max(float(mb.right), 1.0), max(float(mb.top), 1.0)))
    return c, buf


def merge_overlay(page: PageObject, c: canvas.Canvas, buf: io.BytesIO, under: bool = False) -> None:
    c.showPage()
    c.save()
    buf.seek(0)
    overlay = PdfReader(buf).pages[0]
    if under:
        page.merge_transformed_page(overlay, (1, 0, 0, 1, 0, 0), over=False)
    else:
        page.merge_page(overlay)


def save(writer: PdfWriter, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        writer.write(f)
    return out


def fit_text(text: str, max_chars: int = 2000) -> str:
    return text.replace("\r", "")[:max_chars]
