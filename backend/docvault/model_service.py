"""Gestion des modèles : modèle actif, changement en un clic, téléchargements, suppression.

Le téléchargement d'un modèle est la seule connexion à Internet que l'application peut faire, et seulement
quand l'utilisateur le demande. Elle ne transporte aucune donnée : elle récupère un fichier public
(Hugging Face pour le moteur intégré, registre d'Ollama pour Ollama).
"""
from __future__ import annotations

import hashlib
import logging
import threading
import time
from pathlib import Path

import httpx

from . import catalog, providers
from .config import settings
from .db import Database
from .engine import engine
from .jobs import JobQueue

log = logging.getLogger("docvault.models")

# état du dernier changement de modèle, affiché par l'interface
SWITCH: dict = {"etat": "pret", "message": "", "cible": None, "depuis": 0.0}
_CANCEL: dict[str, threading.Event] = {}
HF_BASE = "https://huggingface.co"         # remplacé dans les tests par un serveur local


# ------------------------------------------------------------------ démarrage et changement

def activate_at_startup(db: Database) -> bool:
    """Charge le modèle choisi par l'utilisateur lors de la session précédente."""
    act = providers.get_active(db)
    try:
        p = providers.get(db, act["provider"])
    except KeyError:
        p, act = providers.get(db, "integre"), {"provider": "integre", "model": Path(settings.llm_model).name}
    if p.kind == "integre":
        model = act["model"]
        builtin: providers.Builtin = p  # type: ignore[assignment]
        try:
            path = builtin.path(model) if model else None
        except ValueError:
            path = None
        if not path or not path.exists():         # fichier supprimé à la main : retour au modèle de setup
            path = Path(settings.llm_model)
            model = path.name
            providers.set_active(db, "integre", model)
        providers.set_current(p, model)
        log.info("  · modèle : %s", providers.CURRENT["label"])
        return engine.start_llm(str(path), p.context(model))
    providers.set_current(p, act["model"])
    log.info("  · modèle : %s via %s (le moteur intégré n'est pas lancé)", act["model"], p.nom)
    return True


def switch(db: Database, provider_id: str, model: str) -> dict:
    """Change le modèle actif. Les conversations sont en base : elles continuent avec le nouveau modèle."""
    if SWITCH["etat"] == "chargement":
        raise RuntimeError("Un changement de modèle est déjà en cours.")
    p = providers.get(db, provider_id)
    if p.kind == "integre":
        names = {m["id"] for m in p.installed()}
        if model not in names:
            raise ValueError("Ce modèle n'est pas installé.")
    elif not p.available():
        raise RuntimeError(f"{p.nom} ne répond pas sur {p.url}. Lancez-le, puis réessayez.")
    elif model not in {m["id"] for m in p.installed()}:
        raise ValueError(f"Ce modèle n'est pas installé dans {p.nom}.")

    prev_p: providers.Provider | None = providers.CURRENT["provider"]
    prev_model = providers.CURRENT["model"]
    previous = None
    if prev_p is not None and prev_p.kind == "integre" and engine.model_path:
        previous = (engine.model_path, prev_p.context(prev_model))

    SWITCH.update(etat="chargement", message="", cible={"provider": p.id, "model": model,
                                                        "nom": p.label(model)}, depuis=time.time())

    def done(ok: bool, message: str) -> None:
        if ok:
            providers.set_current(p, model)
            providers.set_active(db, p.id, model)
            db.log("modele_change", {"fournisseur": p.id, "modele": model})
            invalidate()
            SWITCH.update(etat="pret", message="")
        else:
            SWITCH.update(etat="erreur", message=message)

    if p.kind == "integre":
        path = str(p.path(model))  # type: ignore[attr-defined]
        if engine.state == "pret" and engine.model_path == path:
            done(True, "")
        else:
            engine.switch(path, p.context(model), previous, done)
    else:
        # autre fournisseur : on libère la mémoire occupée par le moteur intégré
        if engine.managed and engine.state in ("pret", "erreur"):
            engine.switch(None, 0, None, done)
        else:
            done(True, "")
    return status(db)


def status(db: Database) -> dict:
    cur = providers.CURRENT
    p = cur["provider"]
    etat = SWITCH["etat"]
    if etat != "chargement" and p is not None and p.kind == "integre" and engine.state in ("chargement", "erreur"):
        etat = engine.state
    return {"provider": p.id if p else None, "provider_nom": p.nom if p else None, "model": cur["model"],
            "nom": cur["label"], "contexte": cur["context"], "etat": etat,
            "message": SWITCH["message"] or (engine.message if etat == "erreur" else ""),
            "cible": SWITCH["cible"] if etat == "chargement" else None}


# ------------------------------------------------------------------ inventaire des fournisseurs

_SCAN: dict = {"t": 0.0, "data": None, "running": False}
_SCAN_LOCK = threading.Lock()
SCAN_MAX_AGE = 20.0


def _probe(p: providers.Provider) -> dict:
    item = {**p.public(), "disponible": False, "installes": [], "erreur": None}
    try:
        item["disponible"] = p.available()
        if item["disponible"] or p.kind == "integre":
            item["installes"] = p.installed()
    except Exception as e:  # noqa: BLE001 - un fournisseur en panne ne doit pas bloquer la page
        item["disponible"], item["erreur"] = False, str(e)[:200]
    return item


def scan(db: Database) -> list[dict]:
    """Interroge tous les fournisseurs en parallèle : la durée est celle du plus lent, pas leur somme."""
    from concurrent.futures import ThreadPoolExecutor
    provs = providers.all_providers(db)
    with ThreadPoolExecutor(max_workers=max(1, len(provs))) as ex:
        data = list(ex.map(_probe, provs))
    with _SCAN_LOCK:
        _SCAN.update(t=time.time(), data=data)
    return data


def inventory(db: Database, fresh: bool = False) -> list[dict]:
    """Inventaire mis en cache : réponse immédiate, rafraîchie en arrière-plan quand elle a vieilli.

    Les modèles du moteur intégré (simple lecture du dossier) sont toujours à jour.
    """
    with _SCAN_LOCK:
        data, age, running = _SCAN["data"], time.time() - _SCAN["t"], _SCAN["running"]
    if fresh or data is None:
        return scan(db)
    if age > SCAN_MAX_AGE and not running:
        def bg() -> None:
            try:
                scan(db)
            finally:
                _SCAN["running"] = False
        _SCAN["running"] = True
        threading.Thread(target=bg, name="inventaire-modeles", daemon=True).start()
    out = []
    for item in data:
        if item["kind"] == "integre":
            item = {**item, "installes": providers.get(db, "integre").installed()}
        out.append(item)
    return out


def invalidate() -> None:
    """Après un changement (téléchargement, suppression, serveur ajouté) : prochain appel à jour."""
    with _SCAN_LOCK:
        _SCAN["data"], _SCAN["t"] = None, 0.0


def warm_up(db: Database) -> None:
    """Au démarrage, en arrière-plan : la page Modèles et le sélecteur du chat s'ouvrent sans attente."""
    def run() -> None:
        try:
            catalog.hardware()
            scan(db)
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=run, name="inventaire-initial", daemon=True).start()


# ------------------------------------------------------------------ téléchargements

def _fmt(n: float) -> str:
    return f"{n / 1e9:.2f}".replace(".", ",") + " Go"


def download_builtin(payload: dict, progress) -> dict:
    """Télécharge un modèle du catalogue depuis Hugging Face, avec reprise et vérification SHA-256."""
    entry = catalog.by_id(payload["catalogue"])
    if not entry:
        raise ValueError("Modèle inconnu du catalogue.")
    cancel = _CANCEL.setdefault(payload["cle"], threading.Event())
    dest = catalog.models_dir() / entry["fichier"]
    part = dest.with_name(dest.name + ".part")
    if dest.exists():
        return {"fichier": dest.name, "nom": entry["nom"]}
    total_expected = 0
    url = f"{HF_BASE}/{entry['repo']}/resolve/main/{entry['fichier']}"
    done = part.stat().st_size if part.exists() else 0
    need = entry["taille_go"] * 1e9 - done
    free = catalog.disk_free_go() * 1e9
    if free < need + 0.5e9:
        raise RuntimeError(f"Espace disque insuffisant : il faut {_fmt(need + 0.5e9)} libres, il reste {_fmt(free)}.")
    # connexion Internet volontaire : seule exception au fonctionnement hors ligne
    client = httpx.Client(timeout=httpx.Timeout(60.0, connect=20.0), follow_redirects=True, trust_env=True,
                          headers={"User-Agent": "DocVault"})
    try:
        headers = {"Range": f"bytes={done}-"} if done else {}
        with client.stream("GET", url, headers=headers) as r:
            if r.status_code == 416:          # déjà complet
                pass
            elif r.status_code not in (200, 206):
                raise RuntimeError(f"Téléchargement refusé par le serveur ({r.status_code}).")
            else:
                if r.status_code == 200:
                    done = 0
                length = int(r.headers.get("content-length", 0))
                total_expected = done + length
                mode = "ab" if r.status_code == 206 else "wb"
                t0, last, start_done = time.time(), 0.0, done
                with open(part, mode) as f:
                    for chunk in r.iter_bytes(4 << 20):
                        if cancel.is_set():
                            raise RuntimeError("Téléchargement annulé. Il reprendra où il s'est arrêté si vous le relancez.")
                        f.write(chunk)
                        done += len(chunk)
                        now = time.time()
                        if now - last > 0.7:
                            speed = (done - start_done) / max(now - t0, 0.1)
                            progress(0.95 * done / max(total_expected, 1),
                                     f"{_fmt(done)} sur {_fmt(total_expected)} — {speed / 1e6:.0f} Mo/s".replace(".", ","))
                            last = now
    finally:
        client.close()
    progress(0.96, "Vérification de l'empreinte SHA-256…")
    h = hashlib.sha256()
    with open(part, "rb") as f:
        for b in iter(lambda: f.read(8 << 20), b""):
            if cancel.is_set():
                raise RuntimeError("Vérification annulée.")
            h.update(b)
    if h.hexdigest() != entry["sha256"]:
        part.unlink(missing_ok=True)
        raise RuntimeError("Le fichier téléchargé est corrompu (empreinte incorrecte). Relancez le téléchargement.")
    part.replace(dest)
    _CANCEL.pop(payload["cle"], None)
    return {"fichier": dest.name, "nom": entry["nom"]}


def pull_ollama(db: Database, payload: dict, progress) -> dict:
    p = providers.get(db, payload["provider"])
    if not isinstance(p, providers.Ollama):
        raise ValueError("Ce fournisseur ne permet pas le téléchargement.")
    if not p.available():
        raise RuntimeError("Ollama ne répond pas. Lancez-le, puis réessayez.")
    cancel = _CANCEL.setdefault(payload["cle"], threading.Event())
    p.pull(payload["model"], progress, cancel.is_set)
    _CANCEL.pop(payload["cle"], None)
    invalidate()
    return {"model": payload["model"]}


def start_download(db: Database, queue: JobQueue, provider_id: str, catalog_id: str | None, model: str | None) -> str:
    key = f"{provider_id}:{catalog_id or model}"
    running = db.one("SELECT id FROM jobs WHERE kind IN ('modele_telechargement','modele_ollama') "
                     "AND status IN ('en_attente','en_cours') AND payload LIKE ?", (f'%"cle": "{key}"%',))
    if running:
        return running["id"]
    _CANCEL[key] = threading.Event()
    if provider_id == "integre":
        entry = catalog.by_id(catalog_id or "")
        if not entry:
            raise ValueError("Modèle inconnu du catalogue.")
        if (catalog.models_dir() / entry["fichier"]).exists():
            raise ValueError("Ce modèle est déjà installé.")
        return queue.submit("modele_telechargement", {"catalogue": entry["id"], "nom": entry["nom"], "cle": key})
    name = (model or "").strip()
    if not name or any(c in name for c in " \"'\\"):
        raise ValueError("Nom de modèle Ollama invalide (ex. : ministral-3:3b).")
    return queue.submit("modele_ollama", {"provider": provider_id, "model": name, "nom": name, "cle": key})


def cancel_download(db: Database, jid: str) -> None:
    j = db.one("SELECT payload, status FROM jobs WHERE id=?", (jid,))
    if not j:
        raise KeyError(jid)
    import json
    key = json.loads(j["payload"]).get("cle")
    if j["status"] == "en_attente":
        db.run("UPDATE jobs SET status='erreur', message='Téléchargement annulé.' WHERE id=?", (jid,))
    if key in _CANCEL:
        _CANCEL[key].set()


def downloads(db: Database) -> list[dict]:
    import json
    rows = db.all("SELECT id, kind, payload, status, progress, message, updated_at FROM jobs "
                  "WHERE kind IN ('modele_telechargement','modele_ollama') "
                  "AND (status IN ('en_attente','en_cours') OR updated_at > ?) ORDER BY created_at DESC",
                  (time.time() - 600,))
    out = []
    for r in rows:
        pl = json.loads(r["payload"])
        out.append({"id": r["id"], "provider": pl.get("provider", "integre"), "catalogue": pl.get("catalogue"),
                    "model": pl.get("model"), "nom": pl.get("nom"), "statut": r["status"],
                    "progression": r["progress"], "message": r["message"]})
    return out


def delete(db: Database, provider_id: str, model: str) -> None:
    cur = providers.CURRENT
    if cur["provider"] is not None and cur["provider"].id == provider_id and cur["model"] == model:
        raise ValueError("C'est le modèle utilisé actuellement : choisissez-en un autre avant de le supprimer.")
    p = providers.get(db, provider_id)
    if p.kind == "integre":
        path = p.path(model)  # type: ignore[attr-defined]
        if path.name == catalog.embeddings_file():
            raise ValueError("Le modèle de recherche sémantique ne peut pas être supprimé.")
        if not path.exists():
            raise KeyError(model)
        path.unlink()
    elif isinstance(p, providers.Ollama):
        p.delete(model)
    else:
        raise ValueError(f"Supprimez ce modèle depuis {p.nom}.")
    db.log("modele_supprime", {"fournisseur": provider_id, "modele": model})
    invalidate()


def register(db: Database, queue: JobQueue) -> None:
    queue.register("modele_telechargement", "reseau", lambda pl, pr: download_builtin(pl, pr))
    queue.register("modele_ollama", "reseau", lambda pl, pr: pull_ollama(db, pl, pr))
