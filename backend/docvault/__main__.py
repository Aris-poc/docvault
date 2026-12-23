"""Lanceur DocVault : démarre les moteurs d'IA locaux, l'application, puis ouvre le navigateur.

    python -m docvault             démarrage normal
    python -m docvault --no-browser
"""
from __future__ import annotations

import argparse
import atexit
import logging
import os
import signal
import sys
import time
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import __version__
from .config import settings
from .engine import engine, free_port, kill_stale_engines

log = logging.getLogger("docvault")


def _setup_logging() -> None:
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s : %(message)s")
    fh = RotatingFileHandler(settings.logs_dir / "docvault.log", maxBytes=5_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(logging.Formatter("%(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(fh)
    log.addHandler(sh)
    log.propagate = True


def start_engines() -> bool:
    """Moteur de recherche (toujours intégré) puis modèle de langage choisi par l'utilisateur."""
    from .db import Database
    from .model_service import activate_at_startup

    ok = engine.start_embeddings()
    db = Database(settings.db_path)
    return activate_at_startup(db) and ok


def main() -> None:
    ap = argparse.ArgumentParser(prog="docvault")
    ap.add_argument("--no-browser", action="store_true", help="ne pas ouvrir le navigateur")
    ap.add_argument("--port", type=int, default=None)
    args = ap.parse_args()

    _setup_logging()
    atexit.register(engine.stop_all)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    log.info("DocVault %s — démarrage", __version__)
    log.info("Profil : %s | GPU : %s", settings.profile, settings.gpu_name or "aucun")
    kill_stale_engines()
    if not start_engines():
        log.error("\nLe moteur d'IA n'a pas pu démarrer. Consultez %s", settings.logs_dir)
        log.error("Les outils PDF restent utilisables ; l'analyse IA ne le sera pas.\n")

    port = free_port(args.port or settings.port)
    settings.port = port
    url = f"http://127.0.0.1:{port}/auth?t={settings.secret()}"

    import uvicorn
    from .app import create_app

    app = create_app()

    def announce() -> None:
        log.info("\n" + "=" * 64)
        log.info("  DocVault est prêt. Ouvrez ce lien dans votre navigateur :")
        log.info("  %s", url)
        log.info("  (Ctrl+C dans cette fenêtre pour arrêter DocVault)")
        log.info("=" * 64 + "\n")
        if not args.no_browser:
            try:
                webbrowser.open(url)
            except Exception:  # noqa: BLE001
                pass

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False)
    server = uvicorn.Server(config)

    import threading

    def wait_and_announce() -> None:
        while not server.started:
            time.sleep(0.2)
        announce()

    threading.Thread(target=wait_and_announce, daemon=True).start()
    try:
        server.run()
    finally:
        engine.stop_all()


if __name__ == "__main__":
    main()
