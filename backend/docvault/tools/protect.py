"""Sécurité et protection : mot de passe, déverrouillage, permissions, métadonnées, filigrane,
signature visuelle et signature électronique (PAdES, avec le certificat de l'utilisateur).

Les mots de passe ne sont jamais enregistrés (ni en base, ni dans les journaux).
"""
from __future__ import annotations

import base64
import io
import math
import secrets
import tempfile
from datetime import datetime
from pathlib import Path

import pikepdf

from ..pdf_ops import PdfOpError, parse_pages
from .common import FONT, FONT_BOLD, Box, color, merge_overlay, new_overlay, open_writer, save


def _open(src: Path, password: str = "") -> pikepdf.Pdf:
    try:
        return pikepdf.open(src, password=password or "")
    except pikepdf.PasswordError:
        raise PdfOpError("Mot de passe incorrect." if password else
                         "Ce PDF est protégé par un mot de passe : déverrouillez-le d'abord.")


def protect(src: Path, out: Path, user_password: str, owner_password: str = "", *, allow_print: bool = True,
            allow_copy: bool = False, allow_modify: bool = False, allow_annotate: bool = False) -> dict:
    """Chiffrement AES-256. Le mot de passe d'ouverture est obligatoire ; le mot de passe propriétaire
    (qui lève les restrictions) est généré s'il n'est pas fourni."""
    if not user_password or len(user_password) < 4:
        raise PdfOpError("Choisissez un mot de passe d'au moins 4 caractères.")
    owner = owner_password or secrets.token_urlsafe(18)
    perms = pikepdf.Permissions(
        accessibility=True, extract=allow_copy, modify_annotation=allow_annotate, modify_assembly=allow_modify,
        modify_form=allow_annotate or allow_modify, modify_other=allow_modify,
        print_lowres=allow_print, print_highres=allow_print)
    with _open(src) as pdf:
        pdf.save(out, encryption=pikepdf.Encryption(owner=owner, user=user_password, R=6, allow=perms))
    return {"chiffrement": "AES-256", "mot_de_passe_proprietaire_fourni": bool(owner_password)}


def restrict(src: Path, out: Path, owner_password: str, **allow) -> dict:
    """Permissions seules : le document s'ouvre sans mot de passe mais certaines actions sont bloquées."""
    if not owner_password or len(owner_password) < 4:
        raise PdfOpError("Choisissez un mot de passe propriétaire d'au moins 4 caractères.")
    perms = pikepdf.Permissions(
        accessibility=True, extract=allow.get("allow_copy", False),
        modify_annotation=allow.get("allow_annotate", False), modify_assembly=allow.get("allow_modify", False),
        modify_form=allow.get("allow_annotate", False), modify_other=allow.get("allow_modify", False),
        print_lowres=allow.get("allow_print", True), print_highres=allow.get("allow_print", True))
    with _open(src) as pdf:
        pdf.save(out, encryption=pikepdf.Encryption(owner=owner_password, user="", R=6, allow=perms))
    return {"permissions": {k: bool(v) for k, v in allow.items()}}


def unlock(src: Path, out: Path, password: str) -> dict:
    """Retire la protection. Exige le mot de passe : on ne contourne jamais une protection."""
    with _open(src, password) as pdf:
        was = pdf.is_encrypted
        pdf.save(out)
    return {"etait_protege": was}


def is_encrypted(src: Path) -> bool:
    try:
        with pikepdf.open(src) as pdf:
            return pdf.is_encrypted
    except pikepdf.PasswordError:
        return True


def strip_metadata(src: Path, out: Path) -> dict:
    with _open(src) as pdf:
        removed = [str(k) for k in pdf.docinfo.keys()]
        for k in list(pdf.docinfo.keys()):
            del pdf.docinfo[k]
        if "/Metadata" in pdf.Root:
            del pdf.Root.Metadata
        for page in pdf.pages:
            for k in ("/PieceInfo", "/Metadata"):
                if k in page.obj:
                    del page.obj[k]
        pdf.save(out, fix_metadata_version=False)
    return {"champs_supprimes": removed}


META_FIELDS = {"title": ("/Title", "dc:title"), "author": ("/Author", "dc:creator"),
               "subject": ("/Subject", "dc:description"), "keywords": ("/Keywords", "pdf:Keywords")}


def read_metadata(src: Path) -> dict:
    with _open(src) as pdf:
        return {k: str(pdf.docinfo.get(v[0], "")) for k, v in META_FIELDS.items()}


def set_metadata(src: Path, out: Path, fields: dict) -> dict:
    with _open(src) as pdf:
        with pdf.open_metadata(set_pikepdf_as_editor=False) as meta:
            for k, (info_key, xmp_key) in META_FIELDS.items():
                if k not in fields:
                    continue
                v = str(fields[k] or "").strip()[:500]
                if v:
                    if xmp_key == "dc:creator":
                        meta[xmp_key] = [v]
                    else:
                        meta[xmp_key] = v
                elif xmp_key in meta:
                    del meta[xmp_key]
        for k, (info_key, _x) in META_FIELDS.items():
            if k in fields:
                v = str(fields[k] or "").strip()[:500]
                if v:
                    pdf.docinfo[info_key] = v
                elif info_key in pdf.docinfo:
                    del pdf.docinfo[info_key]
        pdf.docinfo["/ModDate"] = datetime.now().strftime("D:%Y%m%d%H%M%S")
        pdf.save(out)
    return {"champs": [k for k in fields if k in META_FIELDS]}


def watermark(src: Path, out: Path, text: str, *, opacity: float = 0.18, size: int = 60, angle: int = 45,
              hexcolor: str = "#c8102e", pages: str = "", mosaic: bool = False, under: bool = False) -> dict:
    text = (text or "").strip()[:120]
    if not text:
        raise PdfOpError("Indiquez le texte du filigrane.")
    w = open_writer(src)
    targets = set(parse_pages(pages, len(w.pages))) if pages and pages.strip() else set(range(1, len(w.pages) + 1))
    col = color(hexcolor, opacity)
    for i, page in enumerate(w.pages, start=1):
        if i not in targets:
            continue
        box = Box(page)
        c, buf = new_overlay(page)
        c.setFillColor(col)
        c.setFont(FONT_BOLD, size)
        tw = c.stringWidth(text, FONT_BOLD, size)
        if mosaic:
            step_x, step_y = tw + size * 2, size * 4
            diag = math.hypot(box.w, box.h)
            c.saveState()
            c.translate(box.x0 + box.w / 2, box.y0 + box.h / 2)
            c.rotate(angle)
            y = -diag
            while y < diag:
                x = -diag
                while x < diag:
                    c.drawString(x, y, text)
                    x += step_x
                y += step_y
            c.restoreState()
        else:
            c.saveState()
            c.translate(box.x0 + box.w / 2, box.y0 + box.h / 2)
            c.rotate(angle)
            c.drawCentredString(0, -size / 3, text)
            c.restoreState()
        merge_overlay(page, c, buf, under=under)
    save(w, out)
    return {"pages": len(targets)}


def _decode_image(data_url: str) -> bytes:
    if not data_url.startswith("data:image/"):
        raise PdfOpError("Image invalide.")
    try:
        raw = base64.b64decode(data_url.split(",", 1)[1], validate=False)
    except Exception:  # noqa: BLE001
        raise PdfOpError("Image illisible.")
    if len(raw) > 8 * 1024 * 1024:
        raise PdfOpError("Image trop lourde (8 Mo maximum).")
    return raw


POSITIONS = {
    "bas-droite": (0.62, 0.84), "bas-gauche": (0.06, 0.84), "bas-centre": (0.34, 0.84),
    "haut-droite": (0.62, 0.05), "haut-gauche": (0.06, 0.05),
}


def visual_signature(src: Path, out: Path, image: str, *, page: int | str = "derniere",
                     position: str = "bas-droite", width: float = 0.3, label: str = "") -> dict:
    """Appose l'image d'une signature (dessinée ou importée), avec une mention facultative et la date."""
    from reportlab.lib.utils import ImageReader

    raw = _decode_image(image)
    w = open_writer(src)
    n = len(w.pages)
    pno = n if page in ("derniere", "", None) else int(page)
    if not 1 <= pno <= n:
        raise PdfOpError(f"La page {pno} n'existe pas.")
    pg = w.pages[pno - 1]
    box = Box(pg)
    img = ImageReader(io.BytesIO(raw))
    iw, ih = img.getSize()
    nx, ny = POSITIONS.get(position, POSITIONS["bas-droite"])
    width = max(0.08, min(0.6, float(width)))
    nh = width * box.w * ih / iw / box.h
    x, y, ww, hh = box.rect(nx, ny - nh + 0.08, width, nh)
    c, buf = new_overlay(pg)
    c.drawImage(img, x, y, ww, hh, mask="auto")
    mention = (label.strip() + " — " if label.strip() else "") + "signé le " + datetime.now().strftime("%d/%m/%Y")
    c.setFont(FONT, 8)
    c.setFillColor(color("#333333"))
    c.drawString(x, y - 10, mention[:120])
    merge_overlay(pg, c, buf)
    save(w, out)
    return {"page": pno}


def digital_signature(src: Path, out: Path, p12: bytes, p12_password: str, *, reason: str = "",
                      location: str = "", signer_name: str = "") -> dict:
    """Signature électronique PAdES avec un certificat PKCS#12 (.p12 / .pfx) fourni par l'utilisateur.

    Garantit l'intégrité du document et l'identité du signataire au sens du certificat utilisé.
    Une signature « qualifiée » eIDAS exige un certificat délivré par un prestataire qualifié.
    """
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.sign import signers

    if is_encrypted(src):
        raise PdfOpError("Déverrouillez le PDF avant de le signer.")
    with tempfile.NamedTemporaryFile(suffix=".p12", delete=False) as t:
        t.write(p12)
        p12_path = t.name
    try:
        signer = signers.SimpleSigner.load_pkcs12(p12_path, passphrase=(p12_password or "").encode() or None)
    finally:
        Path(p12_path).unlink(missing_ok=True)
    if signer is None:
        raise PdfOpError("Certificat illisible ou mot de passe du certificat incorrect.")
    subject = signer.signing_cert.subject.human_friendly
    meta = signers.PdfSignatureMetadata(field_name="SignatureDocVault", reason=reason or None,
                                        location=location or None, name=signer_name or None)
    with open(src, "rb") as inf:
        w = IncrementalPdfFileWriter(inf, strict=False)
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "wb") as outf:
            signers.sign_pdf(w, meta, signer=signer, output=outf)
    return {"certificat": subject}
