"""File de tâches persistante (SQLite) avec reprise après interruption, en parallèle.

Files indépendantes, chacune avec son nombre de tâches simultanées :
- « extraction » : texte des pages, OCR, découpage (plusieurs documents à la fois) ;
- « indexation » : vecteurs de recherche sémantique (plusieurs documents à la fois) ;
- « resume »     : résumés rédigés par le modèle (un à la fois : le modèle ne sert qu'une génération à la fois) ;
- « pdf »        : outils PDF ;
- « reseau »     : téléchargements de modèles demandés par l'utilisateur.

Un petit document n'attend donc plus derrière un gros : chaque étape avance pour plusieurs documents.
Dans une file, les tâches passent par priorité (demandes de l'utilisateur d'abord, petits documents
avant les gros), puis par ordre d'arrivée.

Au démarrage, une tâche restée « en_cours » repasse « en_attente » et reprend ; les traitements sautent
le travail déjà fait. Une tâche dont le document est supprimé s'arrête à son prochain point de contrôle.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import traceback
from typing import Callable

from .db import Database, new_id

log = logging.getLogger("docvault.jobs")

Handler = Callable[[dict, Callable[[float, str], None]], dict | None]


def default_workers() -> dict[str, int]:
    cores = os.cpu_count() or 2
    par = 2 if cores <= 4 else 3
    return {"extraction": par, "indexation": par, "resume": 1, "pdf": 2, "reseau": 1}


class JobCancelled(Exception):
    """Levée au point de contrôle suivant quand le document de la tâche a été supprimé."""


class JobYield(Exception):
    """Une tâche longue cède sa place à une tâche plus urgente : elle repasse en attente et reprendra
    là où elle en était (le travail déjà fait est conservé)."""


class JobQueue:
    def __init__(self, db: Database, workers: dict[str, int] | None = None):
        self.db = db
        self.workers = workers or default_workers()
        self.handlers: dict[str, tuple[str, Handler]] = {}
        self._wake = {q: threading.Event() for q in self.workers}
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._running: dict[str, str] = {}          # job id -> doc id
        self._cancelled: set[str] = set()
        self._lock = threading.Lock()

    def register(self, kind: str, queue: str, fn: Handler) -> None:
        self.handlers[kind] = (queue, fn)

    def submit(self, kind: str, payload: dict, priority: int = 5) -> str:
        queue = self.handlers[kind][0]
        jid = new_id()
        now = time.time()
        payload = {**payload, "priority": priority}
        self.db.run("INSERT INTO jobs(id, queue, kind, payload, status, priority, created_at, updated_at) "
                    "VALUES (?,?,?,?, 'en_attente', ?, ?, ?)",
                    (jid, queue, kind, json.dumps(payload, ensure_ascii=False), priority, now, now))
        self._wake[queue].set()
        return jid

    def pending(self, kind: str, doc_id: str, extra: str = "") -> dict | None:
        """Tâche du même type pour ce document, en attente ou en cours (évite les doublons)."""
        return self.db.one("SELECT id FROM jobs WHERE kind=? AND status IN ('en_attente','en_cours') "
                           "AND payload LIKE ? AND payload LIKE ?", (kind, f'%"{doc_id}"%', f"%{extra}%"))

    def more_urgent(self, queue: str, priority: int) -> bool:
        """Une tâche plus prioritaire attend-elle dans cette file ?"""
        return self.db.one("SELECT 1 AS x FROM jobs WHERE queue=? AND status='en_attente' AND priority < ? LIMIT 1",
                           (queue, priority)) is not None

    def get(self, jid: str) -> dict | None:
        j = self.db.one("SELECT * FROM jobs WHERE id=?", (jid,))
        if j:
            j["payload"] = json.loads(j["payload"])
            j["result"] = json.loads(j["result"]) if j["result"] else None
        return j

    def cancel_doc(self, doc_id: str) -> int:
        """Annule les tâches d'un document supprimé : celles en attente tout de suite, celles en cours
        à leur prochain point de contrôle. Les autres documents reprennent aussitôt."""
        n = self.db.run("UPDATE jobs SET status='annule', message='Document supprimé', updated_at=? "
                        "WHERE status='en_attente' AND payload LIKE ?", (time.time(), f'%"doc_id": "{doc_id}"%'))
        with self._lock:
            for jid, d in self._running.items():
                if d == doc_id:
                    self._cancelled.add(jid)
                    n += 1
        return n

    def start(self) -> None:
        self.db.run("UPDATE jobs SET status='en_attente', message='Reprise après interruption' "
                    "WHERE status='en_cours'")
        for q, n in self.workers.items():
            for i in range(n):
                t = threading.Thread(target=self._loop, args=(q,), name=f"worker-{q}-{i + 1}", daemon=True)
                t.start()
                self._threads.append(t)

    @property
    def stopping(self) -> bool:
        return self._stop.is_set()

    def stop(self) -> None:
        self._stop.set()
        for e in self._wake.values():
            e.set()

    def _next(self, queue: str) -> dict | None:
        with self.db.tx() as c:          # BEGIN IMMEDIATE : deux fils ne prennent jamais la même tâche
            r = c.execute("SELECT * FROM jobs WHERE queue=? AND status='en_attente' "
                          "ORDER BY priority, created_at LIMIT 1", (queue,)).fetchone()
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
            self._wake[queue].set()       # réveille un autre fil s'il reste des tâches
            self._run(job)

    def _run(self, job: dict) -> None:
        jid = job["id"]
        _, fn = self.handlers[job["kind"]]
        payload = json.loads(job["payload"])
        with self._lock:
            self._running[jid] = payload.get("doc_id", "")

        def progress(p: float, msg: str = "") -> None:
            if jid in self._cancelled:
                raise JobCancelled()
            self.db.run("UPDATE jobs SET progress=?, message=?, updated_at=? WHERE id=?",
                        (max(0.0, min(1.0, p)), msg, time.time(), jid))

        try:
            result = fn(payload, progress)
            if jid in self._cancelled:
                raise JobCancelled()
            self.db.run("UPDATE jobs SET status='termine', progress=1, message='Terminé', result=?, "
                        "updated_at=? WHERE id=?",
                        (json.dumps(result or {}, ensure_ascii=False), time.time(), jid))
        except JobYield:
            log.info("Tâche %s (%s) mise en pause au profit d'une tâche plus urgente", jid, job["kind"])
            self.db.run("UPDATE jobs SET status='en_attente', message='En pause : un traitement plus urgent passe devant', "
                        "updated_at=? WHERE id=?", (time.time(), jid))
            self._wake[job["queue"]].set()
        except JobCancelled:
            log.info("Tâche %s (%s) annulée : document supprimé", jid, job["kind"])
            self.db.run("UPDATE jobs SET status='annule', message='Document supprimé', updated_at=? WHERE id=?",
                        (time.time(), jid))
        except Exception as e:  # noqa: BLE001 - toute erreur doit être rapportée à l'utilisateur
            if self._stop.is_set():
                # DocVault se ferme : les moteurs s'arrêtent sous la tâche. Elle reprendra au prochain démarrage.
                log.info("Tâche %s (%s) interrompue par la fermeture : reprise au prochain démarrage", jid, job["kind"])
                self.db.run("UPDATE jobs SET status='en_attente', message='Reprise au prochain démarrage', "
                            "updated_at=? WHERE id=?", (time.time(), jid))
                return
            log.error("Tâche %s (%s) en échec : %s\n%s", jid, job["kind"], e, traceback.format_exc())
            self.db.run("UPDATE jobs SET status='erreur', message=?, updated_at=? WHERE id=?",
                        (str(e)[:500], time.time(), jid))
        finally:
            with self._lock:
                self._running.pop(jid, None)
                self._cancelled.discard(jid)
