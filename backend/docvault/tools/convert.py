"""Conversions de documents, entièrement locales.

Vers PDF :
- Word, Excel, PowerPoint, OpenDocument, RTF, TXT, HTML : LibreOffice en mode sans interface ;
- images JPG/PNG/… : reportlab (pages A4 ou au format de l'image).
Depuis PDF :
- Word (.docx) : texte, titres, paragraphes, tableaux et images reconstruits ; la mise en page exacte
  n'est PAS reproduite (un PDF ne contient pas la structure du document d'origine) ;
- Excel (.xlsx) / CSV : tableaux détectés (pdfplumber), une feuille par tableau ;
- PowerPoint (.pptx) : une diapositive par page (image fidèle), le texte de la page en notes ;
- images (PNG/JPG) : une image par page ;
- texte (.txt) et images contenues dans le PDF.
"""
from __future__ import annotations

import csv
import io
import os
import re
import shutil
import subprocess
import tempfile
import threading
import zipfile
from pathlib import Path
from statistics import median
from typing import Callable

import pdfplumber
import pikepdf
import pypdfium2 as pdfium
from PIL import Image, ImageOps

from ..config import ROOT, settings
from ..pdf_ops import PdfOpError, parse_pages
from ..pdf_text import _LOCK as PDFIUM_LOCK

OFFICE_EXT = {".doc", ".docx", ".odt", ".rtf", ".txt", ".xls", ".xlsx", ".ods", ".csv",
              ".ppt", ".pptx", ".odp", ".html", ".htm"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".gif", ".webp"}
_SOFFICE_LOCK = threading.Lock()


# ---------------------------------------------------------------- LibreOffice

def soffice_path() -> str | None:
    if settings.soffice and Path(settings.soffice).exists():
        return settings.soffice
    base = ROOT / "runtime" / "libreoffice"
    if base.exists():
        for name in ("soffice.exe", "soffice.com", "soffice"):
            hit = next(base.rglob(name), None)
            if hit:
                return str(hit)
    return shutil.which("soffice") or shutil.which("libreoffice")


def office_available() -> bool:
    return soffice_path() is not None


_EXTERNAL = re.compile(r"""(\s(?:src|href|background|poster|data)\s*=\s*["']?)\s*(?:https?:|//|ftp:|file:)[^"'\s>]*""",
                       re.IGNORECASE)


def sanitize_html(html: str) -> str:
    """Supprime scripts et ressources distantes : la conversion ne doit jamais contacter Internet."""
    html = re.sub(r"<script\b.*?</script\s*>", "", html, flags=re.IGNORECASE | re.DOTALL)
    html = re.sub(r"<(iframe|object|embed)\b.*?(</\1\s*>|/>)", "", html, flags=re.IGNORECASE | re.DOTALL)
    html = re.sub(r"<link\b[^>]*>", "", html, flags=re.IGNORECASE)
    html = re.sub(r"@import[^;]+;", "", html, flags=re.IGNORECASE)
    html = re.sub(r"url\(\s*['\"]?(?:https?:|//)[^)]*\)", "none", html, flags=re.IGNORECASE)
    return _EXTERNAL.sub(r'\1#', html)


def office_to_pdf(src: Path, out: Path, timeout: int = 300) -> Path:
    exe = soffice_path()
    if not exe:
        raise PdfOpError("LibreOffice n'est pas installé : relancez setup.cmd pour l'ajouter.")
    ext = src.suffix.lower()
    if ext not in OFFICE_EXT:
        raise PdfOpError(f"Format non pris en charge : {ext}")
    work = Path(tempfile.mkdtemp(prefix="docvault-conv-"))
    try:
        inp = work / ("entree" + ext)
        if ext in (".html", ".htm"):
            raw = src.read_bytes().decode("utf-8", errors="replace")
            inp.write_text(sanitize_html(raw), encoding="utf-8")
        else:
            shutil.copyfile(src, inp)
        profile = (work / "profil").as_uri()
        cmd = [exe, f"-env:UserInstallation={profile}", "--headless", "--norestore", "--nolockcheck",
               "--nodefault", "--convert-to", "pdf", "--outdir", str(work), str(inp)]
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        with _SOFFICE_LOCK:
            try:
                r = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=flags,
                                   env={**os.environ, "SAL_USE_VCLPLUGIN": "svp"} if os.name != "nt" else None)
            except subprocess.TimeoutExpired:
                raise PdfOpError("La conversion a pris trop de temps (plus de 5 minutes).")
        produced = work / "entree.pdf"
        if not produced.exists():
            err = (r.stderr or b"").decode(errors="replace")[-300:]
            raise PdfOpError(f"LibreOffice n'a pas pu convertir ce fichier. {err}".strip())
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(produced), out)
        return out
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---------------------------------------------------------------- Images -> PDF

def images_to_pdf(paths: list[Path], out: Path, page_format: str = "a4", margin_mm: float = 10) -> Path:
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    if not paths:
        raise PdfOpError("Ajoutez au moins une image.")
    out.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(out))
    m = max(0.0, margin_mm) * 72 / 25.4
    for p in paths:
        try:
            img = ImageOps.exif_transpose(Image.open(p))
        except Exception:  # noqa: BLE001
            raise PdfOpError(f"Image illisible : {p.name}")
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        iw, ih = img.size
        b = io.BytesIO()
        img.save(b, format="JPEG" if p.suffix.lower() in (".jpg", ".jpeg") else "PNG", quality=92)
        reader = ImageReader(io.BytesIO(b.getvalue()))
        if page_format == "image":
            pw, ph = iw * 72 / 150, ih * 72 / 150          # 150 ppp
            c.setPageSize((pw, ph))
            c.drawImage(reader, 0, 0, pw, ph)
        else:
            pw, ph = landscape(A4) if iw > ih else A4
            c.setPageSize((pw, ph))
            s = min((pw - 2 * m) / iw, (ph - 2 * m) / ih)
            w, h = iw * s, ih * s
            c.drawImage(reader, (pw - w) / 2, (ph - h) / 2, w, h)
        c.showPage()
    c.save()
    return out


# ---------------------------------------------------------------- PDF -> images, texte

def pdf_to_images(src: Path, out_dir: Path, fmt: str = "png", dpi: int = 150, pages: str = "", stem: str = "page") -> Path:
    fmt = "jpg" if fmt in ("jpg", "jpeg") else "png"
    dpi = max(50, min(400, int(dpi)))
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    with PDFIUM_LOCK:
        doc = pdfium.PdfDocument(str(src))
        try:
            targets = parse_pages(pages, len(doc)) if pages and pages.strip() else list(range(1, len(doc) + 1))
            for p in targets:
                page = doc[p - 1]
                img = page.render(scale=dpi / 72).to_pil()
                page.close()
                f = out_dir / f"{stem}_p{p:03d}.{fmt}"
                if fmt == "jpg":
                    img.convert("RGB").save(f, quality=90)
                else:
                    img.save(f)
                files.append(f)
        finally:
            doc.close()
    if len(files) == 1:
        return files[0]
    z = out_dir / f"{stem}_images.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.write(f, f.name)
    return z


def extract_embedded_images(src: Path, out_dir: Path, stem: str = "document") -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    files, seen = [], set()
    with pikepdf.open(src) as pdf:
        for pi, page in enumerate(pdf.pages, start=1):
            for name, raw in page.images.items():
                if raw.objgen in seen:
                    continue
                seen.add(raw.objgen)
                try:
                    pim = pikepdf.PdfImage(raw)
                    if pim.width < 16 or pim.height < 16:
                        continue
                    target = out_dir / f"{stem}_p{pi:03d}_{len(files) + 1:03d}"
                    written = pim.extract_to(fileprefix=str(target))
                    files.append(Path(written))
                except Exception:  # noqa: BLE001 - format d'image non exportable : ignoré
                    continue
    if not files:
        raise PdfOpError("Aucune image exploitable trouvée dans ce PDF.")
    z = out_dir / f"{stem}_images_extraites.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.write(f, f.name)
    return z


def pdf_to_text(src: Path, out: Path, page_texts: dict[int, str] | None = None) -> Path:
    from ..pdf_text import extract_pages
    texts = extract_pages(src)
    parts = []
    for i, t in enumerate(texts, start=1):
        if page_texts and len(t.strip()) < 30 and page_texts.get(i):
            t = page_texts[i]
        parts.append(f"===== Page {i} =====\n{t}\n")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(parts), encoding="utf-8-sig")
    return out


# ---------------------------------------------------------------- Tableaux

def _clean_cell(v) -> str:
    return re.sub(r"\s+", " ", str(v)).strip() if v is not None else ""


def find_tables(src: Path, progress: Callable[[float, str], None] | None = None) -> list[dict]:
    tables = []
    with pdfplumber.open(src) as pdf:
        n = len(pdf.pages)
        for i, page in enumerate(pdf.pages, start=1):
            if progress:
                progress(0.8 * i / max(n, 1), f"Recherche de tableaux, page {i} sur {n}")
            for t in page.find_tables():
                rows = [[_clean_cell(c) for c in r] for r in t.extract()]
                rows = [r for r in rows if any(r)]
                if len(rows) >= 2 and max(len(r) for r in rows) >= 2:
                    tables.append({"page": i, "bbox": t.bbox, "rows": rows})
    return tables


def _number(v: str):
    s = v.replace("\u202f", "").replace("\u00a0", "").replace(" ", "").replace("€", "").replace("%", "")
    if re.fullmatch(r"-?\d+(,\d+)?", s):
        return float(s.replace(",", ".")) if "," in s else int(s)
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", s):
        return float(s.replace(".", "").replace(",", "."))
    return v


def pdf_to_xlsx(src: Path, out: Path, progress=None) -> dict:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    tables = find_tables(src, progress)
    if not tables:
        raise PdfOpError("Aucun tableau détecté dans ce document. (Pour un PDF scanné, lancez d'abord l'OCR.)")
    wb = Workbook()
    wb.remove(wb.active)
    per_page: dict[int, int] = {}
    for t in tables:
        per_page[t["page"]] = per_page.get(t["page"], 0) + 1
        ws = wb.create_sheet(f"Page {t['page']} - T{per_page[t['page']]}"[:31])
        for r_i, row in enumerate(t["rows"], start=1):
            for c_i, v in enumerate(row, start=1):
                cell = ws.cell(row=r_i, column=c_i, value=_number(v) if r_i > 1 else v)
                if r_i == 1:
                    cell.font = Font(bold=True)
                    cell.fill = PatternFill("solid", fgColor="EDEFF3")
        for col in ws.columns:
            width = max((len(str(c.value)) for c in col if c.value is not None), default=8)
            ws.column_dimensions[col[0].column_letter].width = min(60, max(8, width + 2))
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return {"tableaux": len(tables)}


def pdf_to_csv(src: Path, out_dir: Path, stem: str, progress=None) -> tuple[Path, int]:
    tables = find_tables(src, progress)
    if not tables:
        raise PdfOpError("Aucun tableau détecté dans ce document.")
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for k, t in enumerate(tables, start=1):
        f = out_dir / f"{stem}_p{t['page']}_tableau{k}.csv"
        with open(f, "w", newline="", encoding="utf-8-sig") as fh:
            csv.writer(fh, delimiter=";").writerows(t["rows"])          # « ; » : format attendu par Excel en français
        files.append(f)
    if len(files) == 1:
        return files[0], 1
    z = out_dir / f"{stem}_tableaux_csv.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.write(f, f.name)
    return z, len(files)


# ---------------------------------------------------------------- PDF -> Word

def pdf_to_docx(src: Path, out: Path, progress: Callable[[float, str], None] | None = None) -> dict:
    from docx import Document
    from docx.enum.text import WD_BREAK
    from docx.shared import Pt, Inches

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    stats = {"paragraphes": 0, "titres": 0, "tableaux": 0, "images": 0}
    with pdfplumber.open(src) as pdf:
        n = len(pdf.pages)
        all_sizes = [ch["size"] for p in pdf.pages[: min(n, 30)] for ch in p.chars if ch.get("text", "").strip()]
        body = median(all_sizes) if all_sizes else 11.0
        for pi, page in enumerate(pdf.pages, start=1):
            if progress:
                progress(0.9 * pi / max(n, 1), f"Page {pi} sur {n}")
            items = []          # (haut, type, contenu)
            tables = [t for t in page.find_tables() if len(t.extract()) >= 2]
            boxes = [t.bbox for t in tables]

            def inside(x0, top, x1, bottom):
                return any(x0 >= b[0] - 2 and x1 <= b[2] + 2 and top >= b[1] - 2 and bottom <= b[3] + 2 for b in boxes)

            for t in tables:
                items.append((t.bbox[1], "table", [[_clean_cell(c) for c in r] for r in t.extract()]))
            lines = [l for l in page.extract_text_lines(return_chars=True, strip=True)
                     if l["text"].strip() and not inside(l["x0"], l["top"], l["x1"], l["bottom"])]
            para, last = None, None
            for l in lines:
                sizes = [c["size"] for c in l["chars"] if c.get("text", "").strip()] or [body]
                size = median(sizes)
                bold = sum("bold" in (c.get("fontname") or "").lower() for c in l["chars"]) > len(l["chars"]) / 2
                heading = (size >= body * 1.2 or (bold and len(l["text"]) < 90)) and len(l["text"]) < 160
                gap = (l["top"] - last["bottom"]) if last else 999
                if para and not heading and not para["heading"] and gap < size * 0.9 and abs(size - para["size"]) < 1:
                    joiner = "" if para["text"].endswith("-") else " "
                    para["text"] = (para["text"][:-1] if joiner == "" else para["text"]) + joiner + l["text"]
                else:
                    if para:
                        items.append((para["top"], "para", para))
                    para = {"text": l["text"], "size": size, "heading": heading, "bold": bold, "top": l["top"]}
                last = l
            if para:
                items.append((para["top"], "para", para))
            # images de la page (rendu de la zone, fidèle quel que soit le codage d'origine)
            pic_boxes = [im for im in page.images if (im["x1"] - im["x0"]) > 40 and (im["bottom"] - im["top"]) > 40]
            if pic_boxes:
                with PDFIUM_LOCK:
                    d = pdfium.PdfDocument(str(src))
                    try:
                        pg = d[pi - 1]
                        scale = 150 / 72
                        full = pg.render(scale=scale).to_pil().convert("RGB")
                        pg.close()
                    finally:
                        d.close()
                for im in pic_boxes[:20]:
                    crop = full.crop((int(im["x0"] * scale), int(im["top"] * scale),
                                      int(im["x1"] * scale), int(im["bottom"] * scale)))
                    items.append((im["top"], "image", (crop, (im["x1"] - im["x0"]) / 72)))
            items.sort(key=lambda it: it[0])
            for _top, kind, val in items:
                if kind == "para":
                    if val["heading"]:
                        level = 1 if val["size"] >= body * 1.5 else 2
                        doc.add_heading(val["text"], level=level)
                        stats["titres"] += 1
                    else:
                        p = doc.add_paragraph(val["text"])
                        if val["bold"]:
                            for r in p.runs:
                                r.bold = True
                        stats["paragraphes"] += 1
                elif kind == "table":
                    rows = [r for r in val if any(r)]
                    ncol = max(len(r) for r in rows)
                    table = doc.add_table(rows=len(rows), cols=ncol)
                    table.style = "Table Grid"
                    for r_i, r in enumerate(rows):
                        for c_i in range(ncol):
                            table.cell(r_i, c_i).text = r[c_i] if c_i < len(r) else ""
                    doc.add_paragraph()
                    stats["tableaux"] += 1
                else:
                    img, width_in = val
                    b = io.BytesIO()
                    img.save(b, format="PNG")
                    b.seek(0)
                    doc.add_picture(b, width=Inches(min(6.3, max(0.5, width_in))))
                    stats["images"] += 1
            if pi < n:
                doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    if not any(stats.values()):
        raise PdfOpError("Aucun texte trouvé : ce PDF semble scanné. Lancez d'abord l'OCR.")
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)
    return stats


# ---------------------------------------------------------------- PDF -> PowerPoint

def pdf_to_pptx(src: Path, out: Path, progress=None) -> dict:
    from pptx import Presentation
    from pptx.util import Emu

    from ..pdf_text import extract_pages

    texts = extract_pages(src)
    prs = Presentation()
    with PDFIUM_LOCK:
        d = pdfium.PdfDocument(str(src))
        try:
            w0, h0 = d[0].get_size()
            prs.slide_width = Emu(int(w0 / 72 * 914400))
            prs.slide_height = Emu(int(h0 / 72 * 914400))
            blank = prs.slide_layouts[6]
            n = len(d)
            for i in range(n):
                if progress:
                    progress(0.9 * i / max(n, 1), f"Diapositive {i + 1} sur {n}")
                pg = d[i]
                img = pg.render(scale=150 / 72).to_pil().convert("RGB")
                pg.close()
                b = io.BytesIO()
                img.save(b, format="PNG")
                b.seek(0)
                s = prs.slides.add_slide(blank)
                s.shapes.add_picture(b, 0, 0, width=prs.slide_width, height=prs.slide_height)
                if texts[i].strip():
                    s.notes_slide.notes_text_frame.text = texts[i][:20000]
        finally:
            d.close()
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(out)
    return {"diapositives": n}
