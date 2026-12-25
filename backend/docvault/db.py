"""Base SQLite : documents, pages, fragments (avec vecteurs), résumés, conversations, tâches."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    size INTEGER NOT NULL,
    pages INTEGER NOT NULL,
    indexed INTEGER NOT NULL DEFAULT 0,      -- 1 = analysé par l'IA
    status TEXT NOT NULL DEFAULT 'fichier',  -- fichier | en_attente | indexation | pret | erreur
    progress REAL NOT NULL DEFAULT 0,
    message TEXT,
    text_pages INTEGER,                      -- pages avec couche texte
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS pages (
    doc_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_no INTEGER NOT NULL,
    text TEXT NOT NULL,
    PRIMARY KEY (doc_id, page_no)
);

CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page_no INTEGER NOT NULL,
    seq INTEGER NOT NULL,
    section TEXT,
    text TEXT NOT NULL,
    embedding BLOB
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(doc_id);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    text, content='chunks', content_rowid='id', tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts(rowid, text) VALUES (new.id, new.text);
END;
CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, text) VALUES ('delete', old.id, old.text);
END;

CREATE TABLE IF NOT EXISTS summary_parts (
    doc_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    idx INTEGER NOT NULL,
    page_start INTEGER NOT NULL,
    page_end INTEGER NOT NULL,
    content TEXT NOT NULL,
    PRIMARY KEY (doc_id, idx)
);

CREATE TABLE IF NOT EXISTS summaries (
    doc_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    content TEXT NOT NULL,
    model TEXT,
    duration_s REAL,
    created_at REAL NOT NULL,
    PRIMARY KEY (doc_id, kind)
);

CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    doc_id TEXT REFERENCES documents(id) ON DELETE CASCADE,   -- NULL : conversation sur plusieurs documents
    title TEXT NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL,                      -- user | assistant
    content TEXT NOT NULL,
    meta TEXT,                               -- JSON : citations, contrôles, durée
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    queue TEXT NOT NULL,                     -- ia | pdf
    kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    status TEXT NOT NULL,                    -- en_attente | en_cours | termine | erreur
    progress REAL NOT NULL DEFAULT 0,
    message TEXT,
    result TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(queue, status, created_at);

CREATE TABLE IF NOT EXISTS operations (
    id TEXT PRIMARY KEY,
    tool TEXT NOT NULL,
    inputs TEXT NOT NULL,                    -- JSON
    output_name TEXT,
    output_path TEXT,
    status TEXT NOT NULL,
    message TEXT,
    duration_ms INTEGER,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS journal (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    action TEXT NOT NULL,
    detail TEXT
);
"""


def new_id() -> str:
    return uuid.uuid4().hex[:16]


class Database:
    def __init__(self, path: Path):
        self.path = path
        self._local = threading.local()
        with self.conn() as c:
            c.executescript(SCHEMA)
            c.execute("INSERT OR IGNORE INTO meta(key, value) VALUES ('schema_version', ?)",
                      (str(SCHEMA_VERSION),))
            self._migrate(c)

    @staticmethod
    def _migrate(c: sqlite3.Connection) -> None:
        """Ajouts de colonnes des versions récentes (bases créées par une version antérieure)."""
        def has(table: str, col: str) -> bool:
            return any(r[1] == col for r in c.execute(f"PRAGMA table_info({table})"))
        if not has("documents", "texte_pret"):
            # texte extrait et découpé : le document peut être interrogé (recherche par mots-clés)
            c.execute("ALTER TABLE documents ADD COLUMN texte_pret INTEGER NOT NULL DEFAULT 0")
            c.execute("UPDATE documents SET texte_pret=1 WHERE indexed=1 OR id IN (SELECT DISTINCT doc_id FROM chunks)")
        # conversations sur plusieurs documents (0.7) : doc_id devient facultatif, liste des documents à part
        notnull = [r[3] for r in c.execute("PRAGMA table_info(conversations)") if r[1] == "doc_id"]
        if notnull and notnull[0]:
            c.execute("PRAGMA foreign_keys=OFF")
            c.executescript("""
                CREATE TABLE conversations_v7 (
                    id TEXT PRIMARY KEY,
                    doc_id TEXT REFERENCES documents(id) ON DELETE CASCADE,
                    title TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                INSERT INTO conversations_v7 SELECT id, doc_id, title, created_at, updated_at FROM conversations;
                DROP TABLE conversations;
                ALTER TABLE conversations_v7 RENAME TO conversations;
                CREATE INDEX IF NOT EXISTS conversations_doc ON conversations(doc_id);
            """)
            c.execute("PRAGMA foreign_keys=ON")
        c.execute("""CREATE TABLE IF NOT EXISTS conversation_docs (
                        conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                        doc_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                        position INTEGER NOT NULL,           -- étiquette stable : D{position}
                        PRIMARY KEY (conversation_id, doc_id))""")
        if not has("jobs", "priority"):
            # plus petit = plus urgent : demandes de l'utilisateur avant les traitements automatiques
            c.execute("ALTER TABLE jobs ADD COLUMN priority INTEGER NOT NULL DEFAULT 5")

    def _connect(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=30, isolation_level=None, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA busy_timeout=30000")
        return c

    @contextmanager
    def conn(self) -> Iterator[sqlite3.Connection]:
        c = getattr(self._local, "c", None)
        if c is None:
            c = self._connect()
            self._local.c = c
        yield c

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        with self.conn() as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                yield c
                c.execute("COMMIT")
            except BaseException:
                c.execute("ROLLBACK")
                raise

    def one(self, sql: str, args: tuple = ()) -> dict | None:
        with self.conn() as c:
            r = c.execute(sql, args).fetchone()
            return dict(r) if r else None

    def all(self, sql: str, args: tuple = ()) -> list[dict]:
        with self.conn() as c:
            return [dict(r) for r in c.execute(sql, args).fetchall()]

    def run(self, sql: str, args: tuple = ()) -> int:
        with self.conn() as c:
            return c.execute(sql, args).rowcount

    def log(self, action: str, detail: dict | str | None = None) -> None:
        d = json.dumps(detail, ensure_ascii=False) if isinstance(detail, dict) else detail
        self.run("INSERT INTO journal(ts, action, detail) VALUES (?, ?, ?)", (time.time(), action, d))
