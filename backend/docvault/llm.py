"""Client des serveurs d'IA locaux.

Aucun appel n'est fait vers Internet : les URL pointent vers ce poste. La génération passe par le
fournisseur du modèle actif (voir providers.py) ; la recherche sémantique reste sur le moteur intégré.
"""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Iterator

import httpx
import numpy as np

from .config import settings


class LlmUnavailable(RuntimeError):
    pass


_client = httpx.Client(timeout=httpx.Timeout(600.0, connect=5.0), trust_env=False)
# Un seul appel de génération à la fois : sur un poste, le GPU ne sert qu'une requête efficacement.
GEN_LOCK = threading.Lock()
# réponses du chat en cours de rédaction : l'indexation sur processeur leur laisse la priorité
ACTIVE_CHATS = 0
_ACTIVE_LOCK = threading.Lock()


def chat_started() -> None:
    global ACTIVE_CHATS
    with _ACTIVE_LOCK:
        ACTIVE_CHATS += 1


def chat_finished() -> None:
    global ACTIVE_CHATS
    with _ACTIVE_LOCK:
        ACTIVE_CHATS = max(0, ACTIVE_CHATS - 1)
_GEN_LOCK = GEN_LOCK


def check_local(url: str) -> None:
    host = httpx.URL(url).host
    if host not in ("127.0.0.1", "localhost", "::1") and os.environ.get("DOCVAULT_ALLOW_LAN_AI") != "1":
        raise LlmUnavailable("Refus : le serveur d'IA doit tourner sur ce poste (127.0.0.1).")


def health(base: str) -> bool:
    """llama-server expose /health (sans bloquer une génération en cours) ; repli sur /v1/models."""
    try:
        r = _client.get(f"{base}/health", timeout=3.0)
        if r.status_code == 200:
            return True
        if r.status_code == 404:
            return _client.get(f"{base}/v1/models", timeout=3.0).status_code == 200
        return False                      # 503 : modèle en cours de chargement
    except httpx.HTTPError:
        return False


def model_name() -> str:
    from .providers import CURRENT
    return CURRENT["label"] or settings.llm_name


def embed(texts: list[str], batch: int = 16) -> np.ndarray:
    """Vecteurs normalisés (cosinus = produit scalaire)."""
    check_local(settings.embed_base)
    out: list[list[float]] = []
    for i in range(0, len(texts), batch):
        part = [t[:6000] for t in texts[i:i + batch]]
        try:
            r = _client.post(f"{settings.embed_base}/v1/embeddings",
                             json={"input": part, "model": "embed"})
        except httpx.HTTPError as e:
            raise LlmUnavailable(f"Serveur d'embeddings injoignable : {e}") from e
        if r.status_code != 200:
            raise LlmUnavailable(f"Erreur du serveur d'embeddings ({r.status_code}) : {r.text[:200]}")
        data = sorted(r.json()["data"], key=lambda d: d["index"])
        out.extend(d["embedding"] for d in data)
    arr = np.asarray(out, dtype=np.float32)
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return arr / norms


def chat_stream(messages: list[dict], max_tokens: int = 900, temperature: float = 0.2,
                background: bool = False) -> Iterator[str]:
    """Génère la réponse morceau par morceau, avec le modèle actif (quel que soit son fournisseur)."""
    from .providers import chat_stream as _provider_stream
    yield from _provider_stream(messages, max_tokens, temperature, background=background)


class LlmPreempted(Exception):
    """Génération d'arrière-plan interrompue parce qu'une question du chat attend le modèle."""


def chat(messages: list[dict], max_tokens: int = 900, temperature: float = 0.2) -> str:
    """Génération d'arrière-plan (résumés) : elle laisse passer les questions du chat.

    Elle ne démarre pas tant qu'une réponse est en cours de rédaction, et s'interrompt si une question
    arrive pendant qu'elle tourne ; elle recommence ensuite. Seul l'appel en cours est refait, les notes
    déjà prises sont conservées.
    """
    for _attempt in range(20):
        waited = 0.0
        while ACTIVE_CHATS > 0 and waited < 900:
            time.sleep(0.3)
            waited += 0.3
        try:
            return "".join(chat_stream(messages, max_tokens, temperature, background=True))
        except LlmPreempted:
            continue
    return "".join(chat_stream(messages, max_tokens, temperature))


def wait_ready(base: str, timeout: float = 180.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if health(base):
            return True
        time.sleep(1.0)
    return False

_check_local = check_local
