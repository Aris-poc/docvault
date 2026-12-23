"""Fournisseurs de modèles de langage : moteur intégré (llama.cpp), Ollama, LM Studio, autre serveur local.

Tous tournent sur ce poste : une adresse qui n'est pas locale est refusée (sauf DOCVAULT_ALLOW_LAN_AI=1).
Le modèle de recherche sémantique (bge-m3) reste toujours celui de DocVault : les index des documents
en dépendent, le changer obligerait à tout réanalyser.
"""
from __future__ import annotations

import json
import queue
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator

import httpx

from . import catalog
from .config import settings
from .db import Database
from .llm import GEN_LOCK, LlmUnavailable, _client, check_local

def _defaults() -> list[dict]:
    return [
        {"id": "integre", "kind": "integre", "nom": "DocVault (llama.cpp intégré)", "url": ""},
        {"id": "ollama", "kind": "ollama", "nom": "Ollama", "url": settings.ollama_url},
        {"id": "lmstudio", "kind": "lmstudio", "nom": "LM Studio", "url": settings.lmstudio_url},
    ]
IGNORED_GGUF = ("mmproj", "mtp-", "dflash-")
# Détection d'un logiciel absent : sous Windows, une connexion refusée sur 127.0.0.1 met ~2 s à échouer
# (le système réessaie) ; un logiciel local qui tourne répond, lui, en quelques millisecondes.
PROBE = httpx.Timeout(1.5, connect=0.4)
SETUP_MODEL_NAME = settings.llm_name      # nom donné par setup au modèle installé par défaut


@dataclass
class Provider:
    id: str
    kind: str
    nom: str
    url: str

    # ------------------------------------------------------------ communs
    @property
    def base(self) -> str:
        return self.url.rstrip("/")

    def public(self) -> dict:
        return {"id": self.id, "kind": self.kind, "nom": self.nom, "url": self.url,
                "peut_telecharger": self.kind in ("integre", "ollama"),
                "peut_supprimer": self.kind in ("integre", "ollama"),
                "retirable": self.kind == "openai"}

    def available(self) -> bool:
        try:
            check_local(self.base)
            r = _client.get(f"{self.base}/v1/models", timeout=PROBE)
            return r.status_code == 200
        except (httpx.HTTPError, LlmUnavailable):
            return False

    def installed(self) -> list[dict]:
        r = _client.get(f"{self.base}/v1/models", timeout=5.0)
        r.raise_for_status()
        return [{"id": m["id"], "nom": m["id"], "taille_go": None} for m in r.json().get("data", [])]

    def context(self, model: str) -> int:
        return 4096           # valeur prudente : le serveur décide de la taille réelle

    def label(self, model: str) -> str:
        return f"{model} ({self.nom})"

    def chat_stream(self, model: str, messages: list[dict], max_tokens: int, temperature: float) -> Iterator[str]:
        check_local(self.base)
        body = {"messages": messages, "max_tokens": max_tokens, "temperature": temperature,
                "top_p": 0.9, "stream": True, "model": model}
        try:
            with _client.stream("POST", f"{self.base}/v1/chat/completions", json=body) as r:
                if r.status_code != 200:
                    r.read()
                    raise LlmUnavailable(f"Erreur du modèle ({r.status_code}) : {r.text[:300]}")
                for line in r.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        delta = json.loads(data)["choices"][0].get("delta", {})
                    except (json.JSONDecodeError, KeyError, IndexError):
                        continue
                    if delta.get("content"):
                        yield delta["content"]
        except httpx.HTTPError as e:
            raise LlmUnavailable(f"{self.nom} injoignable : {e}") from e


class Builtin(Provider):
    """Fichiers GGUF du dossier models/, servis par le llama-server que DocVault lance."""

    @property
    def base(self) -> str:
        return settings.llm_base

    def available(self) -> bool:
        return bool(settings.llama_server) or bool(settings.llm_url)

    def installed(self) -> list[dict]:
        out = []
        emb = catalog.embeddings_file()
        for f in sorted(catalog.models_dir().glob("*.gguf")):
            if f.name == emb or f.name.startswith(IGNORED_GGUF):
                continue
            e = catalog.by_file(f.name)
            out.append({"id": f.name, "nom": e["nom"] if e else f.stem, "catalogue": e["id"] if e else None,
                        "taille_go": round(f.stat().st_size / 1e9, 2)})
        return out

    def path(self, model: str) -> Path:
        p = (catalog.models_dir() / model).resolve()
        if p.parent != catalog.models_dir().resolve() or p.suffix != ".gguf":
            raise ValueError("Nom de modèle invalide.")
        return p

    def context(self, model: str) -> int:
        e = catalog.by_file(model)
        return int(e["contexte"]) if e else settings.llm_ctx

    def label(self, model: str) -> str:
        e = catalog.by_file(model)
        if e:
            return e["nom"]
        if SETUP_MODEL_NAME and Path(settings.llm_model).name == model:
            return SETUP_MODEL_NAME
        return Path(model).stem


class Ollama(Provider):
    def available(self) -> bool:
        try:
            check_local(self.base)
            return _client.get(f"{self.base}/api/version", timeout=PROBE).status_code == 200
        except (httpx.HTTPError, LlmUnavailable):
            return False

    def installed(self) -> list[dict]:
        r = _client.get(f"{self.base}/api/tags", timeout=5.0)
        r.raise_for_status()
        return [{"id": m["name"], "nom": m["name"], "taille_go": round(m.get("size", 0) / 1e9, 2),
                 "details": (m.get("details") or {}).get("parameter_size")} for m in r.json().get("models", [])]

    def context(self, model: str) -> int:
        return 8192           # imposé à chaque requête (num_ctx), Ollama utilisant 4096 par défaut

    def chat_stream(self, model: str, messages: list[dict], max_tokens: int, temperature: float) -> Iterator[str]:
        check_local(self.base)
        body = {"model": model, "messages": messages, "stream": True, "think": False,
                "options": {"num_ctx": 8192, "num_predict": max_tokens, "temperature": temperature, "top_p": 0.9}}
        try:
            with _client.stream("POST", f"{self.base}/api/chat", json=body) as r:
                if r.status_code != 200:
                    r.read()
                    raise LlmUnavailable(f"Erreur d'Ollama ({r.status_code}) : {r.text[:300]}")
                for line in r.iter_lines():
                    if not line.strip():
                        continue
                    data = json.loads(line)
                    if data.get("error"):
                        raise LlmUnavailable(f"Ollama : {data['error']}")
                    piece = (data.get("message") or {}).get("content")
                    if piece:
                        yield piece
                    if data.get("done"):
                        break
        except httpx.HTTPError as e:
            raise LlmUnavailable(f"Ollama injoignable : {e}") from e

    def pull(self, name: str, progress: Callable[[float, str], None], cancelled: Callable[[], bool]) -> None:
        check_local(self.base)
        layers: dict[str, tuple[int, int]] = {}
        client = httpx.Client(timeout=httpx.Timeout(None, connect=5.0), trust_env=False)
        try:
            with client.stream("POST", f"{self.base}/api/pull", json={"model": name, "stream": True}) as r:
                if r.status_code != 200:
                    r.read()
                    raise RuntimeError(f"Ollama refuse le téléchargement ({r.status_code}) : {r.text[:200]}")
                for line in r.iter_lines():
                    if cancelled():
                        raise RuntimeError("Téléchargement annulé.")
                    if not line.strip():
                        continue
                    d = json.loads(line)
                    if d.get("error"):
                        raise RuntimeError(f"Ollama : {d['error']}")
                    if d.get("digest") and d.get("total"):
                        layers[d["digest"]] = (d.get("completed", 0), d["total"])
                    done = sum(c for c, _ in layers.values())
                    total = sum(t for _, t in layers.values()) or 1
                    progress(0.99 * done / total, f"{d.get('status', '')} — {done / 1e9:.1f} Go sur {total / 1e9:.1f} Go"
                             if layers else d.get("status", ""))
        finally:
            client.close()

    def delete(self, name: str) -> None:
        r = _client.request("DELETE", f"{self.base}/api/delete", json={"model": name}, timeout=30.0)
        if r.status_code not in (200, 404):
            raise RuntimeError(f"Ollama : suppression impossible ({r.status_code}).")


class LMStudio(Provider):
    def installed(self) -> list[dict]:
        # API REST de LM Studio : liste aussi les modèles non chargés, avec leur type
        try:
            r = _client.get(f"{self.base}/api/v0/models", timeout=5.0)
            if r.status_code == 200:
                return [{"id": m["id"], "nom": m["id"], "taille_go": None, "charge": m.get("state") == "loaded",
                         "contexte": m.get("loaded_context_length") or m.get("max_context_length")}
                        for m in r.json().get("data", []) if m.get("type") in ("llm", "vlm")]
        except httpx.HTTPError:
            pass
        return [m for m in super().installed() if "embed" not in m["id"].lower()]

    def context(self, model: str) -> int:
        try:
            for m in self.installed():
                if m["id"] == model and m.get("charge") and m.get("contexte"):
                    return int(m["contexte"])
        except (httpx.HTTPError, LlmUnavailable):
            pass
        return 4096           # contexte par défaut de LM Studio au chargement d'un modèle


KINDS = {"integre": Builtin, "ollama": Ollama, "lmstudio": LMStudio, "openai": Provider}


# ------------------------------------------------------------------ registre et modèle actif

def _custom(db: Database) -> list[dict]:
    row = db.one("SELECT value FROM meta WHERE key='fournisseurs'")
    return json.loads(row["value"]) if row else []


def all_providers(db: Database) -> list[Provider]:
    return [KINDS[p["kind"]](p["id"], p["kind"], p["nom"], p["url"]) for p in _defaults() + _custom(db)]


def get(db: Database, pid: str) -> Provider:
    for p in all_providers(db):
        if p.id == pid:
            return p
    raise KeyError(pid)


def add_custom(db: Database, nom: str, url: str) -> dict:
    url = url.strip().rstrip("/")
    if url.endswith("/v1"):
        url = url[:-3]
    if not url.startswith(("http://", "https://")):
        raise ValueError("L'adresse doit commencer par http://")
    check_local(url)
    items = _custom(db)
    pid = "autre-" + str(int(time.time() * 1000))[-8:]
    item = {"id": pid, "kind": "openai", "nom": nom.strip()[:60] or "Serveur local", "url": url}
    items.append(item)
    db.run("INSERT OR REPLACE INTO meta(key, value) VALUES ('fournisseurs', ?)", (json.dumps(items),))
    return item


def remove_custom(db: Database, pid: str) -> None:
    items = [p for p in _custom(db) if p["id"] != pid]
    db.run("INSERT OR REPLACE INTO meta(key, value) VALUES ('fournisseurs', ?)", (json.dumps(items),))


def get_active(db: Database) -> dict:
    row = db.one("SELECT value FROM meta WHERE key='modele_actif'")
    if row:
        return json.loads(row["value"])
    return {"provider": "integre", "model": Path(settings.llm_model).name if settings.llm_model else ""}


def set_active(db: Database, provider: str, model: str) -> None:
    db.run("INSERT OR REPLACE INTO meta(key, value) VALUES ('modele_actif', ?)",
           (json.dumps({"provider": provider, "model": model}),))


# Modèle utilisé par les appels en cours (mis à jour au démarrage et à chaque changement)
CURRENT: dict = {"provider": None, "model": "", "label": "", "context": settings.llm_ctx}


def set_current(p: Provider, model: str) -> None:
    CURRENT.update(provider=p, model=model, label=p.label(model), context=p.context(model))
    settings.llm_name = CURRENT["label"]


def chat_stream(messages: list[dict], max_tokens: int, temperature: float,
                background: bool = False) -> Iterator[str]:
    from .engine import engine
    p: Provider | None = CURRENT["provider"]
    if p is None:
        raise LlmUnavailable("Aucun modèle n'est sélectionné.")
    if p.kind == "integre":
        if engine.state == "chargement":
            raise LlmUnavailable(f"le modèle {CURRENT['label']} est en cours de chargement, réessayez dans un instant.")
        if engine.state == "erreur":
            raise LlmUnavailable(engine.message or "le moteur intégré n'a pas démarré.")
    yield from _run_detached(lambda: p.chat_stream(CURRENT["model"], messages, max_tokens, temperature),
                             background=background)


_END = object()


def _run_detached(make_stream: Callable[[], Iterator[str]], idle_timeout: float = 30.0,
                  background: bool = False) -> Iterator[str]:
    """Exécute la génération dans un fil séparé qui détient seul le verrou du modèle.

    Si le lecteur abandonne la réponse (onglet fermé, bouton Arrêter), la génération s'arrête et le verrou est
    rendu : sans cela, une génération abandonnée pouvait bloquer toutes les questions suivantes.
    """
    q: queue.Queue = queue.Queue(maxsize=64)
    stop = threading.Event()

    def worker() -> None:
        from . import llm as _llm
        with GEN_LOCK:
            try:
                if background and _llm.ACTIVE_CHATS > 0:
                    raise _llm.LlmPreempted()
                for piece in make_stream():
                    if stop.is_set():
                        break
                    if background and _llm.ACTIVE_CHATS > 0:
                        raise _llm.LlmPreempted()     # une question attend : on rend le modèle tout de suite
                    try:
                        q.put(piece, timeout=idle_timeout)   # lecteur disparu : on arrête
                    except queue.Full:
                        stop.set()
                        break
                q.put(_END, timeout=1)
            except Exception as e:  # noqa: BLE001 - transmise au lecteur
                try:
                    q.put(e, timeout=1)
                except queue.Full:
                    pass

    t = threading.Thread(target=worker, name="generation", daemon=True)
    t.start()
    try:
        while True:
            item = q.get()
            if item is _END:
                return
            if isinstance(item, Exception):
                raise item
            yield item
    finally:
        stop.set()
