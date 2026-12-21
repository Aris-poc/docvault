"""Client des serveurs d'IA locaux (API compatible OpenAI : llama.cpp llama-server).

Aucun appel n'est fait vers Internet : les URL pointent vers 127.0.0.1.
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
_GEN_LOCK = threading.Lock()


def _check_local(url: str) -> None:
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
    try:
        r = _client.get(f"{settings.llm_base}/v1/models", timeout=3.0)
        data = r.json().get("data") or []
        return settings.llm_name or (data[0].get("id") if data else "")
    except Exception:
        return settings.llm_name


def embed(texts: list[str], batch: int = 16) -> np.ndarray:
    """Vecteurs normalisés (cosinus = produit scalaire)."""
    _check_local(settings.embed_base)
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


def chat_stream(messages: list[dict], max_tokens: int = 900, temperature: float = 0.2) -> Iterator[str]:
    """Génère la réponse morceau par morceau."""
    _check_local(settings.llm_base)
    body = {"messages": messages, "max_tokens": max_tokens, "temperature": temperature,
            "top_p": 0.9, "stream": True, "model": "llm"}
    with _GEN_LOCK:
        try:
            with _client.stream("POST", f"{settings.llm_base}/v1/chat/completions", json=body) as r:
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
                    piece = delta.get("content")
                    if piece:
                        yield piece
        except httpx.HTTPError as e:
            raise LlmUnavailable(f"Modèle injoignable : {e}") from e


def chat(messages: list[dict], max_tokens: int = 900, temperature: float = 0.2) -> str:
    return "".join(chat_stream(messages, max_tokens, temperature))


def wait_ready(base: str, timeout: float = 180.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if health(base):
            return True
        time.sleep(1.0)
    return False
