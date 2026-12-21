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
import socket
import subprocess
import sys
import time
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import __version__, llm
from .config import settings

log = logging.getLogger("docvault")
_children: list[subprocess.Popen] = []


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


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def _free_port(preferred: int) -> int:
    for p in range(preferred, preferred + 50):
        if _port_free(p):
            return p
    raise RuntimeError("Aucun port local libre trouvé.")


def _stop_children() -> None:
    for p in _children:
        if p.poll() is None:
            p.terminate()
    for p in _children:
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()
    PIDFILE.unlink(missing_ok=True)


PIDFILE = settings.data_dir / "moteurs.pid"


def _kill_stale_engines() -> None:
    """Arrête les moteurs restés actifs après une fermeture brutale (ils occuperaient la mémoire GPU)."""
    if not PIDFILE.exists():
        return
    for line in PIDFILE.read_text().split():
        try:
            pid = int(line)
        except ValueError:
            continue
        try:
            if os.name == "nt":
                out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                                     capture_output=True, text=True, timeout=10).stdout.lower()
                if "llama" in out:
                    subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=10)
                    log.info("  · ancien moteur arrêté (PID %s)", pid)
            else:
                cmd = Path(f"/proc/{pid}/cmdline")
                if cmd.exists() and b"llama" in cmd.read_bytes():
                    os.kill(pid, signal.SIGTERM)
                    log.info("  · ancien moteur arrêté (PID %s)", pid)
        except Exception:  # noqa: BLE001
            pass
    PIDFILE.unlink(missing_ok=True)


def _spawn(name: str, args: list[str]) -> subprocess.Popen:
    logf = open(settings.logs_dir / f"{name}.log", "a", encoding="utf-8", errors="replace")
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    p = subprocess.Popen(args, stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         creationflags=flags)
    _children.append(p)
    with open(PIDFILE, "a") as f:
        f.write(f"{p.pid}\n")
    return p


def _start_engine(name: str, args_for, port: int, attempts: list[int]) -> bool:
    """Démarre un llama-server ; en cas d'échec (mémoire GPU insuffisante…), réessaie avec moins de couches GPU."""
    base = f"http://127.0.0.1:{port}"
    for ngl in attempts:
        log.info("  · %s : démarrage (couches GPU : %s)…", name, ngl)
        p = _spawn(name, args_for(ngl))
        end = time.time() + 240
        while time.time() < end:
            if p.poll() is not None:
                break
            if llm.health(base):
                if name == "llm":
                    settings.llm_gpu_layers = ngl
                return True
            time.sleep(1.0)
        if p.poll() is None:
            p.terminate()
        log.warning("  · %s : échec avec %s couches GPU, nouvel essai…", name, ngl)
    return False


def start_engines() -> bool:
    exe = settings.llama_server
    pre = [exe, *settings.llama_args.split()]
    ok = True
    if settings.embed_url:
        log.info("  · embeddings : serveur externe %s", settings.embed_url)
    else:
        if not exe or not Path(exe).exists() or not Path(settings.embed_model).exists():
            log.error("Moteur d'IA introuvable. Relancez le script setup.")
            return False
        settings.embed_port = _free_port(settings.embed_port)
        ok &= _start_engine("embeddings", lambda ngl: [
            *pre, "-m", settings.embed_model, "--embedding", "--pooling", "cls",
            "-c", "8192", "-b", "2048", "-ub", "2048", "-ngl", str(ngl),
            "--host", "127.0.0.1", "--port", str(settings.embed_port)], settings.embed_port, [0])
    if settings.llm_url:
        log.info("  · modèle : serveur externe %s", settings.llm_url)
    else:
        if not Path(settings.llm_model).exists():
            log.error("Modèle de langage introuvable : %s. Relancez le script setup.", settings.llm_model)
            return False
        settings.llm_port = _free_port(settings.llm_port)
        start = settings.llm_gpu_layers
        attempts = sorted({start, min(start, 24), min(start, 12), 0}, reverse=True)
        ok &= _start_engine("llm", lambda ngl: [
            *pre, "-m", settings.llm_model, "-c", str(settings.llm_ctx), "-ngl", str(ngl),
            "--jinja", "-np", "1", "--host", "127.0.0.1", "--port", str(settings.llm_port)],
            settings.llm_port, attempts)
    return ok


def main() -> None:
    ap = argparse.ArgumentParser(prog="docvault")
    ap.add_argument("--no-browser", action="store_true", help="ne pas ouvrir le navigateur")
    ap.add_argument("--port", type=int, default=None)
    args = ap.parse_args()

    _setup_logging()
    atexit.register(_stop_children)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    log.info("DocVault %s — démarrage", __version__)
    log.info("Profil : %s | modèle : %s | GPU : %s", settings.profile, settings.llm_name or "?",
             settings.gpu_name or "aucun")
    _kill_stale_engines()
    if not start_engines():
        log.error("\nLe moteur d'IA n'a pas pu démarrer. Consultez %s", settings.logs_dir)
        log.error("Les outils PDF restent utilisables ; l'analyse IA ne le sera pas.\n")

    port = _free_port(args.port or settings.port)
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
        _stop_children()


if __name__ == "__main__":
    main()
