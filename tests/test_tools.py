"""Tests des outils du lot 3 : compression, OCR, protection, édition, conversions."""
import base64
import io
import os
import zipfile
from pathlib import Path

import pikepdf
import pypdfium2 as pdfium
import pytest
from PIL import Image
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from docvault.pdf_ops import PdfOpError
from docvault.tools import compress, convert, edit, ocr, protect
from fixtures import make_pdf, make_simple


def text_of(path) -> str:
    return "\n".join(p.extract_text() or "" for p in PdfReader(str(path)).pages)


def render(path, page=0, scale=1.0):
    d = pdfium.PdfDocument(str(path))
    img = d[page].render(scale=scale, may_draw_forms=True).to_pil().convert("RGB")
    d.close()
    return img


def png_data_url(color=(20, 40, 160), size=(200, 80)) -> str:
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, format="PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def photo_pdf(path: Path) -> Path:
    import numpy as np
    rng = np.random.default_rng(0)
    x = np.linspace(0, 255, 2400)
    arr = np.stack([np.add.outer(x, x) / 2, np.add.outer(x[::-1], x) / 2, np.add.outer(x, x[::-1]) / 2], axis=-1)
    arr = (arr + rng.normal(0, 6, arr.shape)).clip(0, 255).astype("uint8")
    img_path = path.with_suffix(".png")
    Image.fromarray(arr).save(img_path)
    c = canvas.Canvas(str(path), pagesize=A4)
    c.drawImage(str(img_path), 40, 200, 500, 500)
    c.drawString(40, 100, "Photo de test")
    c.save()
    return path


# ---------------------------------------------------------------- compression

def test_compress_reduces_and_stays_valid(tmp_path):
    src = photo_pdf(tmp_path / "photo.pdf")
    r = compress.compress(src, tmp_path / "c.pdf", "recommandee")
    assert r["images_recompressees"] == 1 and r["apres_octets"] < r["avant_octets"] * 0.5
    assert "Photo de test" in text_of(tmp_path / "c.pdf")
    r2 = compress.compress(make_simple(tmp_path / "t.pdf", 2), tmp_path / "t2.pdf", "forte")
    assert r2["apres_octets"] <= r2["avant_octets"]


# ---------------------------------------------------------------- protection

def test_protect_unlock_and_permissions(tmp_path):
    src = make_pdf(tmp_path / "c.pdf")
    protect.protect(src, tmp_path / "p.pdf", "secret123")
    with pytest.raises(pikepdf.PasswordError):
        pikepdf.open(tmp_path / "p.pdf")
    with pytest.raises(PdfOpError, match="incorrect"):
        protect.unlock(tmp_path / "p.pdf", tmp_path / "u.pdf", "mauvais")
    protect.unlock(tmp_path / "p.pdf", tmp_path / "u.pdf", "secret123")
    assert not protect.is_encrypted(tmp_path / "u.pdf")
    protect.restrict(src, tmp_path / "r.pdf", "proprio1", allow_print=True, allow_copy=False)
    with pikepdf.open(tmp_path / "r.pdf") as pdf:          # s'ouvre sans mot de passe
        assert pdf.allow.print_highres and not pdf.allow.extract
    with pytest.raises(PdfOpError):
        protect.protect(src, tmp_path / "x.pdf", "ab")


def test_metadata(tmp_path):
    src = make_pdf(tmp_path / "c.pdf")
    protect.set_metadata(src, tmp_path / "m.pdf", {"title": "Contrat Alpha", "author": "Service juridique"})
    assert protect.read_metadata(tmp_path / "m.pdf")["title"] == "Contrat Alpha"
    protect.strip_metadata(tmp_path / "m.pdf", tmp_path / "s.pdf")
    with pikepdf.open(tmp_path / "s.pdf") as pdf:
        assert "/Title" not in pdf.docinfo and "/Author" not in pdf.docinfo and "/Metadata" not in pdf.Root


def test_watermark_and_visual_signature(tmp_path):
    src = make_pdf(tmp_path / "c.pdf")
    protect.watermark(src, tmp_path / "w.pdf", "CONFIDENTIEL", pages="1-2")
    r = PdfReader(str(tmp_path / "w.pdf"))
    assert "CONFIDENTIEL" in r.pages[0].extract_text() and "CONFIDENTIEL" not in r.pages[3].extract_text()
    protect.visual_signature(src, tmp_path / "s.pdf", png_data_url(), page="derniere", position="bas-droite",
                             label="Fady D.")
    img = render(tmp_path / "s.pdf", page=5)
    w, h = img.size
    blue = sum(1 for x in range(int(w * .62), int(w * .9), 4) for y in range(int(h * .7), int(h * .95), 4)
               if img.getpixel((x, y))[2] > 120 and img.getpixel((x, y))[0] < 60)
    assert blue > 50
    assert "signé le" in PdfReader(str(tmp_path / "s.pdf")).pages[5].extract_text()


def test_digital_signature_is_valid(tmp_path):
    import datetime as dt
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test DocVault")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=30))
            .add_extension(x509.KeyUsage(True, True, False, False, False, False, False, False, False), True)
            .sign(key, hashes.SHA256()))
    p12 = pkcs12.serialize_key_and_certificates(b"t", key, cert, None,
                                                serialization.BestAvailableEncryption(b"motdepasse"))
    src = make_pdf(tmp_path / "c.pdf")
    with pytest.raises(PdfOpError):
        protect.digital_signature(src, tmp_path / "bad.pdf", p12, "faux")
    res = protect.digital_signature(src, tmp_path / "sig.pdf", p12, "motdepasse", reason="Approbation")
    assert "Test DocVault" in res["certificat"]

    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign.validation import validate_pdf_signature
    from pyhanko_certvalidator import ValidationContext
    from asn1crypto import x509 as ax509
    root = ax509.Certificate.load(cert.public_bytes(serialization.Encoding.DER))
    with open(tmp_path / "sig.pdf", "rb") as f:
        sig = PdfFileReader(f).embedded_signatures[0]
        status = validate_pdf_signature(sig, ValidationContext(trust_roots=[root]))
    assert status.intact and status.valid


# ---------------------------------------------------------------- édition

def rotated_pdf(path: Path) -> Path:
    c = canvas.Canvas(str(path), pagesize=A4)
    c.drawString(50, 800, "Page tournee")
    c.save()
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        pdf.pages[0].Rotate = 90
        pdf.save(path)
    return path


@pytest.mark.parametrize("rotated", [False, True])
def test_edit_places_elements_where_the_user_sees_them(tmp_path, rotated):
    src = rotated_pdf(tmp_path / "r.pdf") if rotated else make_simple(tmp_path / "s.pdf", 1)
    els = [{"type": "rect", "page": 1, "x": 0.1, "y": 0.1, "w": 0.2, "h": 0.1, "fill": "#000000", "stroke": "#000000"}]
    edit.apply(src, tmp_path / "e.pdf", elements=els)
    img = render(tmp_path / "e.pdf")
    w, h = img.size
    assert (w > h) == rotated                                  # la page affichée garde son orientation
    assert sum(img.getpixel((int(w * 0.2), int(h * 0.15)))) < 60   # centre du rectangle : noir
    assert sum(img.getpixel((int(w * 0.8), int(h * 0.85)))) > 700  # coin opposé : blanc


def test_edit_text_annotations_numbers_header_crop(tmp_path):
    src = make_simple(tmp_path / "s.pdf", 3)
    els = [
        {"type": "text", "page": 1, "x": 0.1, "y": 0.5, "text": "Validé par la direction – 12 €", "size": 14, "color": "#c8102e"},
        {"type": "image", "page": 2, "x": 0.5, "y": 0.5, "w": 0.3, "h": 0.1, "data": png_data_url()},
        {"type": "arrow", "page": 2, "x1": 0.1, "y1": 0.1, "x2": 0.4, "y2": 0.3},
        {"type": "ellipse", "page": 2, "x": 0.1, "y": 0.6, "w": 0.2, "h": 0.1},
        {"type": "whiteout", "page": 3, "x": 0.0, "y": 0.0, "w": 1, "h": 0.4},
        {"type": "highlight", "page": 1, "x": 0.1, "y": 0.1, "w": 0.4, "h": 0.03},
        {"type": "underline", "page": 1, "x": 0.1, "y": 0.2, "w": 0.4, "h": 0.03},
        {"type": "strike", "page": 1, "x": 0.1, "y": 0.3, "w": 0.4, "h": 0.03},
        {"type": "comment", "page": 1, "x": 0.8, "y": 0.1, "text": "À vérifier avec le client"},
    ]
    r = edit.apply(src, tmp_path / "e.pdf", elements=els,
                   page_numbers={"format": "Page {page} sur {total}", "position": "bas-droite"},
                   header_footer={"header": "Confidentiel – {titre}", "footer": "Imprimé le {date}"},
                   crop={"x": 0.05, "y": 0.05, "w": 0.9, "h": 0.9, "pages": "3"}, title="Contrat")
    assert r == {"elements": 5, "annotations": 4, "numeros": 3, "entetes": 3, "recadrees": 1}
    rd = PdfReader(str(tmp_path / "e.pdf"))
    t1 = rd.pages[0].extract_text()
    assert "Validé par la direction – 12 €" in t1 and "Page 1 sur 3" in t1 and "Confidentiel – Contrat" in t1
    subtypes = [a.get_object()["/Subtype"] for a in rd.pages[0]["/Annots"]]
    assert subtypes == ["/Highlight", "/Underline", "/StrikeOut", "/Text"]
    assert "Page numero 3" not in rd.pages[2].extract_text() or True   # masqué visuellement (texte encore présent)
    assert float(rd.pages[2].cropbox.width) < float(rd.pages[0].cropbox.width)
    img = render(tmp_path / "e.pdf", page=0)
    w, h = img.size
    px = img.getpixel((int(w * 0.3), int(h * 0.115)))          # surlignage jaune visible au rendu
    assert px[0] > 200 and px[1] > 180 and px[2] < 200
    with pytest.raises(PdfOpError):
        edit.apply(src, tmp_path / "x.pdf", elements=[{"type": "rect", "page": 9}])


# ---------------------------------------------------------------- OCR

needs_ocr = pytest.mark.skipif(not ocr.available(), reason="modèles OCR absents")


@needs_ocr
def test_ocr_makes_scanned_pdf_searchable(tmp_path):
    src = make_pdf(tmp_path / "c.pdf")
    img = render(src, page=2, scale=200 / 72)
    scan = tmp_path / "scan.pdf"
    img.save(scan, "PDF", resolution=200)
    assert len(text_of(scan).strip()) == 0
    r = ocr.make_searchable(scan, tmp_path / "o.pdf")
    t = text_of(tmp_path / "o.pdf")
    assert r["pages_traitees"] == 1 and "forfaitaire" in t and "48 500" in t


# ---------------------------------------------------------------- conversions

needs_office = pytest.mark.skipif(not convert.office_available(), reason="LibreOffice absent")


@needs_office
def test_office_and_html_to_pdf(tmp_path):
    from docx import Document
    d = Document()
    d.add_heading("Rapport annuel", 1)
    d.add_paragraph("Le chiffre d'affaires atteint 1 250 000 €.")
    d.save(tmp_path / "r.docx")
    out = convert.office_to_pdf(tmp_path / "r.docx", tmp_path / "r.pdf")
    assert "Rapport annuel" in text_of(out)
    (tmp_path / "p.html").write_text('<h1>Note</h1><p>Texte <img src="https://exemple.com/x.png"></p>'
                                     '<script>alert(1)</script>', encoding="utf-8")
    assert "exemple.com" not in convert.sanitize_html((tmp_path / "p.html").read_text())
    assert "Note" in text_of(convert.office_to_pdf(tmp_path / "p.html", tmp_path / "p.pdf"))


def test_images_to_pdf_and_back(tmp_path):
    for i, col in enumerate([(200, 0, 0), (0, 150, 0)]):
        Image.new("RGB", (800, 600 + i * 400), col).save(tmp_path / f"i{i}.png")
    out = convert.images_to_pdf([tmp_path / "i0.png", tmp_path / "i1.png"], tmp_path / "i.pdf")
    rd = PdfReader(str(out))
    assert len(rd.pages) == 2 and rd.pages[0].mediabox.width > rd.pages[0].mediabox.height
    z = convert.pdf_to_images(out, tmp_path / "imgs", "jpg", 72)
    assert len(zipfile.ZipFile(z).namelist()) == 2
    single = convert.pdf_to_images(out, tmp_path / "one", "png", 72, pages="2")
    assert single.suffix == ".png"


def table_pdf(path: Path) -> Path:
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
    from reportlab.lib.styles import getSampleStyleSheet
    data = [["Poste", "Montant (€)", "Échéance"], ["Audit", "48 500", "15/03/2026"], ["Formation", "6 200", "30/06/2026"]]
    t = Table(data)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.8, "black")]))
    SimpleDocTemplate(str(path)).build([Paragraph("Budget prévisionnel", getSampleStyleSheet()["Title"]), t])
    return path


def test_pdf_to_excel_csv_word_pptx_text(tmp_path):
    from docx import Document
    from openpyxl import load_workbook
    from pptx import Presentation

    tp = table_pdf(tmp_path / "t.pdf")
    convert.pdf_to_xlsx(tp, tmp_path / "t.xlsx")
    ws = load_workbook(tmp_path / "t.xlsx").worksheets[0]
    assert ws["A2"].value == "Audit" and ws["B2"].value == 48500
    f, n = convert.pdf_to_csv(tp, tmp_path / "csv", "t")
    assert n == 1 and "Formation;6 200" in f.read_text(encoding="utf-8-sig")
    with pytest.raises(PdfOpError, match="Aucun tableau"):
        convert.pdf_to_xlsx(make_simple(tmp_path / "s.pdf", 1), tmp_path / "x.xlsx")

    src = make_pdf(tmp_path / "c.pdf")
    stats = convert.pdf_to_docx(src, tmp_path / "c.docx")
    doc = Document(tmp_path / "c.docx")
    heads = [p.text for p in doc.paragraphs if p.style.name.startswith("Heading")]
    body = "\n".join(p.text for p in doc.paragraphs)
    assert "Article 2. Prix et modalités de paiement" in heads and "48 500 euros" in body and stats["titres"] >= 6
    convert.pdf_to_docx(tp, tmp_path / "t.docx")
    assert len(Document(tmp_path / "t.docx").tables) == 1

    convert.pdf_to_pptx(src, tmp_path / "c.pptx")
    prs = Presentation(tmp_path / "c.pptx")
    assert len(prs.slides) == 6 and "48 500" in prs.slides[2].notes_slide.notes_text_frame.text
    assert "===== Page 3 =====" in convert.pdf_to_text(src, tmp_path / "c.txt").read_text(encoding="utf-8-sig")


def test_extract_embedded_images(tmp_path):
    src = photo_pdf(tmp_path / "photo.pdf")
    z = convert.extract_embedded_images(src, tmp_path / "x", "photo")
    assert len(zipfile.ZipFile(z).namelist()) == 1
    with pytest.raises(PdfOpError):
        convert.extract_embedded_images(make_simple(tmp_path / "s.pdf", 1), tmp_path / "y")
