"""Outils PDF de base (lot 1) : fusion, division, extraction, suppression, rotation, réorganisation.

Opérations déterministes, sans IA, basées sur pypdf (licence BSD).
Les numéros de pages exposés à l'utilisateur commencent à 1.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

from pypdf import PdfReader, PdfWriter


class PdfOpError(ValueError):
    """Erreur compréhensible par l'utilisateur."""


def parse_pages(spec: str, total: int) -> list[int]:
    """Convertit « 1-3, 5, 8- » en liste de numéros (base 1), dans l'ordre donné, sans doublon.

    « 8- » va jusqu'à la dernière page ; « -3 » va de la page 1 à 3.
    """
    if not spec or not spec.strip():
        raise PdfOpError("Indiquez au moins une page (ex. : 1-3, 5).")
    out: list[int] = []
    for part in re.split(r"[,;\s]+", spec.strip()):
        if not part:
            continue
        m = re.fullmatch(r"(\d*)\s*-\s*(\d*)", part)
        if m:
            a = int(m.group(1)) if m.group(1) else 1
            b = int(m.group(2)) if m.group(2) else total
            if a > b:
                raise PdfOpError(f"Plage invalide : {part}")
            rng = range(a, b + 1)
        elif part.isdigit():
            rng = [int(part)]
        else:
            raise PdfOpError(f"Valeur non comprise : « {part} ».")
        for p in rng:
            if p < 1 or p > total:
                raise PdfOpError(f"La page {p} n'existe pas (le document a {total} pages).")
            if p not in out:
                out.append(p)
    return out


def _reader(path: Path) -> PdfReader:
    r = PdfReader(str(path))
    if r.is_encrypted:
        raise PdfOpError("Ce PDF est protégé par un mot de passe. Le déverrouillage arrive au lot 3.")
    return r


def _write(writer: PdfWriter, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        writer.compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)   # pypdf >= 7
    except TypeError:
        writer.compress_identical_objects(remove_identicals=True, remove_orphans=True)       # pypdf 5-6
    with open(out, "wb") as f:
        writer.write(f)
    return out


def page_count(path: Path) -> int:
    return len(_reader(path).pages)


def merge(paths: list[Path], out: Path) -> Path:
    if len(paths) < 2:
        raise PdfOpError("Sélectionnez au moins deux documents à fusionner.")
    w = PdfWriter()
    for p in paths:
        w.append(_reader(p))
    return _write(w, out)


def select(path: Path, pages: list[int], out: Path) -> Path:
    """Crée un PDF contenant les pages indiquées, dans l'ordre indiqué."""
    r = _reader(path)
    w = PdfWriter()
    for p in pages:
        w.add_page(r.pages[p - 1])
    return _write(w, out)


def extract(path: Path, spec: str, out: Path) -> Path:
    total = page_count(path)
    return select(path, parse_pages(spec, total), out)


def delete(path: Path, spec: str, out: Path) -> Path:
    total = page_count(path)
    remove = set(parse_pages(spec, total))
    keep = [p for p in range(1, total + 1) if p not in remove]
    if not keep:
        raise PdfOpError("Impossible de supprimer toutes les pages du document.")
    return select(path, keep, out)


def reorder(path: Path, order: list[int], out: Path) -> Path:
    total = page_count(path)
    if sorted(order) != list(range(1, total + 1)):
        raise PdfOpError("Le nouvel ordre doit contenir chaque page exactement une fois.")
    return select(path, order, out)


def rotate(path: Path, spec: str, angle: int, out: Path) -> Path:
    if angle not in (90, 180, 270, -90):
        raise PdfOpError("L'angle doit valoir 90, 180 ou 270 degrés.")
    r = _reader(path)
    total = len(r.pages)
    targets = set(parse_pages(spec, total)) if spec and spec.strip() else set(range(1, total + 1))
    w = PdfWriter()
    for i, page in enumerate(r.pages, start=1):
        added = w.add_page(page)
        if i in targets:
            added.rotate(angle)
    return _write(w, out)


def split(path: Path, out_dir: Path, *, every: int | None = None, ranges: str | None = None,
          stem: str = "document") -> Path:
    """Divise en plusieurs PDF, rassemblés dans une archive ZIP.

    every=N : un fichier toutes les N pages. ranges="1-3, 4-10" : un fichier par plage.
    """
    total = page_count(path)
    groups: list[list[int]] = []
    if every:
        if every < 1:
            raise PdfOpError("Le nombre de pages par fichier doit être au moins 1.")
        groups = [list(range(a, min(a + every, total + 1))) for a in range(1, total + 1, every)]
    elif ranges:
        for part in re.split(r"[,;]+", ranges):
            if part.strip():
                groups.append(parse_pages(part, total))
    else:
        raise PdfOpError("Choisissez une division : toutes les N pages, ou des plages.")
    if not groups:
        raise PdfOpError("Aucune plage valide.")
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for i, g in enumerate(groups, start=1):
        name = f"{stem}_partie{i:02d}_p{g[0]}-{g[-1]}.pdf"
        files.append(select(path, g, out_dir / name))
    zpath = out_dir / f"{stem}_division.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, f.name)
    return zpath
