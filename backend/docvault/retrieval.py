"""Recherche hybride dans un document : plein texte (FTS5/BM25) + sémantique (cosinus), fusion RRF."""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass

import numpy as np

from . import llm
from .db import Database

STOPWORDS = set("""
a à au aux avec ce ces cet cette dans de des du elle elles en est et eux il ils je la le les leur
leurs lui ma mais me même mes moi mon ne nos notre nous on ou où par pas pour qu que quel quelle
quelles quels qui sa sans se ses son sont sur ta te tes toi ton tu un une vos votre vous y été être
avoir fait faire peut plus moins très tout tous toute toutes comme si alors donc quoi quand comment
pourquoi combien dit dire selon document documents pdf page pages texte the of and to in is
""".split())


@dataclass
class Hit:
    chunk_id: int
    doc_id: str
    page_no: int
    section: str | None
    text: str
    similarity: float
    fts_rank: int | None
    score: float


class VectorCache:
    """Garde en mémoire les vecteurs d'un document pour éviter de les relire à chaque question."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict[str, tuple[np.ndarray, np.ndarray]] = {}

    def get(self, db: Database, doc_id: str) -> tuple[np.ndarray, np.ndarray]:
        with self._lock:
            if doc_id in self._data:
                return self._data[doc_id]
        rows = db.all("SELECT id, embedding FROM chunks WHERE doc_id=? AND embedding IS NOT NULL ORDER BY id",
                      (doc_id,))
        ids = np.array([r["id"] for r in rows], dtype=np.int64)
        mat = (np.vstack([np.frombuffer(r["embedding"], dtype=np.float32) for r in rows])
               if rows else np.zeros((0, 1), dtype=np.float32))
        d = db.one("SELECT indexed FROM documents WHERE id=?", (doc_id,))
        if d and d["indexed"]:            # index incomplet (en construction) : jamais mis en cache
            with self._lock:
                self._data[doc_id] = (ids, mat)
        return ids, mat

    def drop(self, doc_id: str) -> None:
        with self._lock:
            self._data.pop(doc_id, None)


vectors = VectorCache()


def fts_query(question: str) -> str | None:
    words = re.findall(r"[\wÀ-ÿ'’-]+", question.lower())
    terms = []
    for w in words:
        w = w.strip("'’-")
        for part in re.split(r"['’]", w):
            if len(part) >= 3 and part not in STOPWORDS and part not in terms:
                terms.append(part)
    if not terms:
        return None
    return " OR ".join(f'"{t}"' for t in terms[:16])


def search(db: Database, doc_id: str, question: str, k: int = 6,
           query_vec: np.ndarray | None = None) -> list[Hit]:
    pool = 30
    # 1. plein texte
    fts_ranks: dict[int, int] = {}
    q = fts_query(question)
    if q:
        rows = db.all(
            "SELECT c.id FROM chunks_fts f JOIN chunks c ON c.id = f.rowid "
            "WHERE chunks_fts MATCH ? AND c.doc_id = ? ORDER BY bm25(chunks_fts) LIMIT ?",
            (q, doc_id, pool))
        fts_ranks = {r["id"]: i for i, r in enumerate(rows)}
    # 2. sémantique
    ids, mat = vectors.get(db, doc_id)
    sims: dict[int, float] = {}
    vec_ranks: dict[int, int] = {}
    if len(ids):
        qv = query_vec if query_vec is not None else llm.embed([question])[0]
        scores = mat @ qv
        order = np.argsort(-scores)[:pool]
        for rank, i in enumerate(order):
            vec_ranks[int(ids[i])] = rank
        sims = {int(ids[i]): float(scores[i]) for i in range(len(ids))}
    # 3. fusion (Reciprocal Rank Fusion)
    cand = set(fts_ranks) | set(vec_ranks)
    fused = []
    for cid in cand:
        s = 0.0
        if cid in vec_ranks:
            s += 1.0 / (60 + vec_ranks[cid])
        if cid in fts_ranks:
            s += 1.0 / (60 + fts_ranks[cid])
        fused.append((s, cid))
    fused.sort(reverse=True)
    top = [cid for _, cid in fused[:k]]
    if not top:
        return []
    marks = ",".join("?" * len(top))
    rows = {r["id"]: r for r in db.all(
        f"SELECT id, doc_id, page_no, section, text FROM chunks WHERE id IN ({marks})", tuple(top))}
    hits = []
    for s, cid in fused[:k]:
        r = rows[cid]
        hits.append(Hit(cid, r["doc_id"], r["page_no"], r["section"], r["text"],
                        sims.get(cid, 0.0), fts_ranks.get(cid), s))
    return hits


def search_multi(db: Database, doc_ids: list[str], question: str, k: int = 8,
                 per_doc: int = 4, min_similarity: float = 0.0) -> list[Hit]:
    """Recherche dans plusieurs documents : un seul calcul du vecteur de la question, puis les meilleurs passages
    de chaque document, pris à tour de rôle (le document le plus pertinent d'abord) pour que chaque document
    pertinent soit représenté, même s'il est petit à côté d'un gros."""
    if not doc_ids:
        return []
    qv = None
    if any(len(vectors.get(db, d)[0]) for d in doc_ids):
        qv = llm.embed([question])[0]
    per: list[list[Hit]] = []
    for d in doc_ids:
        hs = [h for h in search(db, d, question, k=per_doc, query_vec=qv)
              if h.similarity >= min_similarity or h.fts_rank is not None]
        if hs:
            per.append(hs)
    per.sort(key=lambda hs: -max(h.similarity for h in hs))
    out: list[Hit] = []
    rank = 0
    while len(out) < k and any(rank < len(hs) for hs in per):
        for hs in per:
            if rank < len(hs) and len(out) < k:
                out.append(hs[rank])
        rank += 1
    return out
