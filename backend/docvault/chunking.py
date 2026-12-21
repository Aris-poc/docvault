"""Découpage du texte en fragments citables.

Règles :
- un fragment ne franchit jamais une page, pour que chaque citation pointe une page exacte ;
- on coupe de préférence aux paragraphes, puis aux phrases ;
- chaque fragment garde le titre de section courant (repéré par heuristique), qui
  améliore la recherche et sert de contexte au modèle.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_HEADING = re.compile(
    r"^(?:(?:article|chapitre|section|titre|partie|annexe)\s+[\w.\-]+.*"
    r"|\d+(?:\.\d+){0,3}\.?\s+\S.*"
    r"|[IVXLC]+\.\s+\S.*)$",
    re.IGNORECASE,
)


@dataclass
class Chunk:
    page_no: int
    seq: int
    section: str | None
    text: str


def is_heading(line: str) -> bool:
    line = line.strip()
    if not (3 <= len(line) <= 90):
        return False
    if line.endswith((".", ",", ";", ":")) and not _HEADING.match(line):
        return False
    if _HEADING.match(line):
        return True
    letters = [c for c in line if c.isalpha()]
    return len(letters) >= 4 and all(c.isupper() for c in letters)


def _split_long(text: str, size: int) -> list[str]:
    """Coupe un paragraphe trop long aux fins de phrase."""
    sentences = re.split(r"(?<=[.!?;])\s+", text)
    parts, cur = [], ""
    for s in sentences:
        while len(s) > size:                     # phrase géante (tableau, liste) : coupe brute
            if cur:
                parts.append(cur.strip())
                cur = ""
            parts.append(s[:size])
            s = s[size:]
        if len(cur) + len(s) + 1 > size and cur:
            parts.append(cur.strip())
            cur = s
        else:
            cur = f"{cur} {s}" if cur else s
    if cur.strip():
        parts.append(cur.strip())
    return parts


def chunk_pages(pages: list[str], size: int = 1400, overlap: int = 200) -> list[Chunk]:
    chunks: list[Chunk] = []
    section: str | None = None
    for page_no, text in enumerate(pages, start=1):
        if not text.strip():
            continue
        paras: list[str] = []
        for block in re.split(r"\n\s*\n", text):
            lines = [l for l in block.split("\n") if l.strip()]
            buf: list[str] = []
            for line in lines:
                if is_heading(line):
                    if buf:
                        paras.append(" ".join(buf))
                        buf = []
                    section = line.strip()[:120]
                    paras.append(line.strip())
                else:
                    buf.append(line.strip())
            if buf:
                paras.append(" ".join(buf))
        pieces: list[str] = []
        for p in paras:
            pieces.extend(_split_long(p, size) if len(p) > size else [p])
        cur, seq, cur_section = "", 0, section
        for piece in pieces:
            if cur and len(cur) + len(piece) + 2 > size:
                chunks.append(Chunk(page_no, seq, cur_section, cur.strip()))
                seq += 1
                tail = cur[-overlap:] if overlap else ""
                tail = tail[tail.find(" ") + 1:] if " " in tail else tail
                cur = f"{tail}\n{piece}" if tail else piece
                cur_section = section
            else:
                cur = f"{cur}\n{piece}" if cur else piece
                if is_heading(piece):
                    cur_section = piece[:120]
        if cur.strip():
            chunks.append(Chunk(page_no, seq, cur_section, cur.strip()))
    return chunks
