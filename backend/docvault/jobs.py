"""File de tâches persistante (SQLite) avec reprise après interruption.

Deux files indépendantes :
- « ia »  : indexation et résumés (lents, un à la fois) ;
- « pdf » : outils PDF (rapides), pour ne pas attendre derrière une indexation.

Au démarrage, une tâche restée « en_cours » (PC éteint, application fermée) repasse
« en_attente » et reprend ; les traitements sont conçus pour sauter le travail déjà fait.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import traceback
from typing import Callable

from .db import Database, new_id

log = logging.getLogger("docvault.jobs")

Handler = Callable[[dict, Callable[[float, str], None]], dict | None]


class JobQueue:
    def __init__(self, db: Database):
        self.db = db
        self.handlers: dict[str, tuple[str, Handler]] = {}
        self._wake = {q: threading.Event() for q in ("ia", "pdf")}
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

    def register(self, kind: str, queue: str, fn: Handler) -> None:
        self.handlers[kind] = (queue, fn)

    def submit(self, kind: str, payload: dict) -> str:
        queue = self.handlers[kind][0]
        jid = new_id()
        now = time.time()
        self.db.run("INSERT INTO jobs(id, queue, kind, payload, status, created_at, updated_at) "
                    "VALUES (?,?,?,?, 'en_attente', ?, ?)",
                    (jid, queue, kind, json.dumps(payload, ensure_ascii=False), now, now))
        self._wake[queue].set()
        return jid

    def get(self, jid: str) -> dict | None:
        j = self.db.one("SELECT * FROM jobs WHERE id=?", (jid,))
        if j:
            j["payload"] = json.loads(j["payload"])
            j["result"] = json.loads(j["result"]) if j["result"] else None
        return j

    def start(self) -> None:
        self.db.run("UPDATE jobs SET status='en_attente', message='Reprise après interruption' "
                    "WHERE status='en_cours'")
        for q in self._wake:
            t = threading.Thread(target=self._loop, args=(q,), name=f"worker-{q}", daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self) -> None:
        self._stop.set()
        for e in self._wake.values():
            e.set()

    def _next(self, queue: str) -> dict | None:
        with self.db.tx() as c:
            r = c.execute("SELECT * FROM jobs WHERE queue=? AND status='en_attente' "
                          "ORDER BY created_at LIMIT 1", (queue,)).fetchone()
            if not r:
                return None
            c.execute("UPDATE jobs SET status='en_cours', attempts=attempts+1, updated_at=? WHERE id=?",
                      (time.time(), r["id"]))
            return dict(r)

    def _loop(self, queue: str) -> None:
        while not self._stop.is_set():
            job = self._next(queue)
            if not job:
                self._wake[queue].wait(timeout=2.0)
                self._wake[queue].clear()
                continue
            self._run(job)

    def _run(self, job: dict) -> None:
        jid = job["id"]
        _, fn = self.handlers[job["kind"]]

        def progress(p: float, msg: str = "") -> None:
            self.db.run("UPDATE jobs SET progress=?, message=?, updated_at=? WHERE id=?",
                        (max(0.0, min(1.0, p)), msg, time.time(), jid))

        try:
            result = fn(json.loads(job["payload"]), progress)
            self.db.run("UPDATE jobs SET status='termine', progress=1, message='Terminé', result=?, "
                        "updated_at=? WHERE id=?",
                        (json.dumps(result or {}, ensure_ascii=False), time.time(), jid))
        except Exception as e:  # noqa: BLE001 - toute erreur doit être rapportée à l'utilisateur
            log.error("Tâche %s (%s) en échec : %s\n%s", jid, job["kind"], e, traceback.format_exc())
            self.db.run("UPDATE jobs SET status='erreur', message=?, updated_at=? WHERE id=?",
                        (str(e)[:500], time.time(), jid))
