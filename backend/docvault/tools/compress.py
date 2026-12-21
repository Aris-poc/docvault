"""Compression de PDF : réduction de la définition des images, recompression JPEG, nettoyage des objets.

Trois niveaux :
- legere      : images au-delà de 220 ppp ramenées à 220 ppp, JPEG qualité 85 ;
- recommandee : 150 ppp, qualité 75 (bon compromis pour l'écran et l'impression bureautique) ;
- forte       : 100 ppp, qualité 55 (envoi par e-mail ; qualité visible réduite).
Une image n'est remplacée que si la nouvelle version est plus petite. Si le fichier final n'est pas plus
léger, l'original est conservé.
"""
from __future__ import annotations

import io
import shutil
from pathlib import Path
from typing import Callable

import pikepdf
from PIL import Image

from ..pdf_ops import PdfOpError

LEVELS = {"legere": (220, 85), "recommandee": (150, 75), "forte": (100, 55)}
SKIP_FILTERS = {"/JBIG2Decode", "/CCITTFaxDecode"}


def _filters(obj) -> set[str]:
    f = obj.get("/Filter")
    if f is None:
        return set()
    return {str(x) for x in f} if isinstance(f, pikepdf.Array) else {str(f)}


def compress(src: Path, out: Path, level: str = "recommandee",
             progress: Callable[[float, str], None] | None = None) -> dict:
    if level not in LEVELS:
        raise PdfOpError("Niveau de compression inconnu.")
    dpi, quality = LEVELS[level]
    before = src.stat().st_size
    try:
        pdf = pikepdf.open(src)
    except pikepdf.PasswordError:
        raise PdfOpError("Ce PDF est protégé par un mot de passe : déverrouillez-le d'abord.")
    seen: set = set()
    replaced = 0
    n = len(pdf.pages)
    for pi, page in enumerate(pdf.pages):
        if progress:
            progress(0.9 * pi / max(n, 1), f"Images de la page {pi + 1} sur {n}")
        try:
            page_w_in = float(page.mediabox[2] - page.mediabox[0]) / 72.0
            page_h_in = float(page.mediabox[3] - page.mediabox[1]) / 72.0
        except Exception:  # noqa: BLE001
            page_w_in = page_h_in = 11.7
        max_w, max_h = int(page_w_in * dpi), int(page_h_in * dpi)
        for _name, raw in page.images.items():
            key = raw.objgen
            if key in seen:
                continue
            seen.add(key)
            if raw.get("/ImageMask") or int(raw.get("/BitsPerComponent", 8)) < 8 or _filters(raw) & SKIP_FILTERS:
                continue
            try:
                pim = pikepdf.PdfImage(raw)
                img = pim.as_pil_image()
            except Exception:  # noqa: BLE001 - espace colorimétrique exotique : image laissée intacte
                continue
            old_len = len(raw.read_raw_bytes())
            if img.mode in ("RGBA", "LA", "P", "CMYK", "I", "I;16", "F", "1"):
                img = img.convert("RGB")
            gray = img.mode == "L"
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            ratio = min(1.0, max_w / img.width if img.width else 1.0, max_h / img.height if img.height else 1.0)
            if ratio < 1.0:
                img = img.resize((max(1, int(img.width * ratio)), max(1, int(img.height * ratio))), Image.LANCZOS)
            b = io.BytesIO()
            img.save(b, format="JPEG", quality=quality, optimize=True)
            data = b.getvalue()
            if len(data) >= old_len * 0.9:
                continue
            raw.write(data, filter=pikepdf.Name.DCTDecode)
            raw.Width, raw.Height = img.width, img.height
            raw.ColorSpace = pikepdf.Name.DeviceGray if gray else pikepdf.Name.DeviceRGB
            raw.BitsPerComponent = 8
            for k in ("/DecodeParms", "/Decode", "/SMaskInData"):
                if k in raw:
                    del raw[k]
            replaced += 1
    if progress:
        progress(0.95, "Enregistrement")
    out.parent.mkdir(parents=True, exist_ok=True)
    pdf.remove_unreferenced_resources()
    pdf.save(out, compress_streams=True, recompress_flate=True,
             object_stream_mode=pikepdf.ObjectStreamMode.generate, linearize=True)
    pdf.close()
    after = out.stat().st_size
    kept_original = False
    if after >= before:
        shutil.copyfile(src, out)
        after, kept_original = before, True
    return {"avant_octets": before, "apres_octets": after, "images_recompressees": replaced,
            "gain_pct": round(100 * (before - after) / before, 1) if before else 0, "original_conserve": kept_original}
