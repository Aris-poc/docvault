"""Pilotage des moteurs llama.cpp lancés par DocVault (modèle de langage et modèle de recherche).

Le modèle de langage peut être changé pendant que l'application tourne : le moteur est arrêté puis relancé
avec le nouveau fichier. Les conversations ne dépendent pas du moteur : elles sont en base et renvoyées
au modèle à chaque question, donc rien n'est perdu.
"""
from __future__ import annotations

import logging
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import llm
from .config import settings

log = logging.getLogger("docvault")
PIDFILE = settings.data_dir / "moteurs.pid"


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def free_port(preferred: int) -> int:
    for p in range(preferred, preferred + 50):
        if port_free(p):
            return p
    raise RuntimeError("Aucun port local libre trouvé.")


def kill_stale_engines() -> None:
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
                if cmd.exists():
                    text = cmd.read_bytes().decode(errors="replace")
                else:  # macOS : pas de /proc
                    text = subprocess.run(["ps", "-p", str(pid), "-o", "command="],
                                          capture_output=True, text=True, timeout=10).stdout
                if "llama" in text:
                    os.kill(pid, signal.SIGTERM)
                    log.info("  · ancien moteur arrêté (PID %s)", pid)
        except Exception:  # noqa: BLE001
            pass
    PIDFILE.unlink(missing_ok=True)


def embeddings_on_gpu() -> bool:
    """Le modèle de recherche (0,6 Go) va sur la carte graphique si elle a de la place à côté du modèle
    de langage : l'indexation est alors bien plus rapide. Sur une petite carte NVIDIA (moins de 6 Go),
    la place est laissée au modèle de langage."""
    backend = (settings.backend or "").lower()
    if backend in ("vulkan", "metal"):
        return True
    if backend == "cuda":
        from .catalog import hardware
        return hardware().get("vram_go", 0) >= 6
    return False


class Engine:
    """État du moteur de langage intégré : arrete | chargement | pret | erreur."""

    def __init__(self) -> None:
        self.children: dict[str, subprocess.Popen] = {}
        self.state = "arrete"
        self.message = ""
        self.model_path = ""
        self.gpu_layers = settings.llm_gpu_layers
        self._switch = threading.Lock()

    # ---------------------------------------------------------------- processus
    def _write_pids(self) -> None:
        pids = [str(p.pid) for p in self.children.values() if p.poll() is None]
        if pids:
            PIDFILE.write_text("\n".join(pids))
        else:
            PIDFILE.unlink(missing_ok=True)

    def _spawn(self, name: str, args: list[str]) -> subprocess.Popen:
        logf = open(settings.logs_dir / f"{name}.log", "a", encoding="utf-8", errors="replace")
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        env = os.environ.copy()
        if sys.platform.startswith("linux"):
            # les archives llama.cpp pour Linux livrent leurs bibliothèques (.so) à côté du programme
            libdir = str(Path(args[0]).resolve().parent)
            env["LD_LIBRARY_PATH"] = libdir + (os.pathsep + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
        p = subprocess.Popen(args, stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             creationflags=flags, env=env)
        self.children[name] = p
        self._write_pids()
        return p

    def _stop(self, name: str) -> None:
        p = self.children.pop(name, None)
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=20)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(timeout=10)
        self._write_pids()

    def stop_all(self) -> None:
        for name in list(self.children):
            self._stop(name)
        PIDFILE.unlink(missing_ok=True)

    def _start(self, name: str, args_for, port: int, attempts: list[int]) -> int | None:
        """Démarre un llama-server ; en cas d'échec (mémoire GPU insuffisante…), réessaie avec moins de couches GPU."""
        base = f"http://127.0.0.1:{port}"
        for ngl in attempts:
            log.info("  · %s : démarrage (couches GPU : %s)…", name, ngl)
            p = self._spawn(name, args_for(ngl))
            end = time.time() + 300
            while time.time() < end:
                if p.poll() is not None:
                    break
                if llm.health(base):
                    return ngl
                time.sleep(1.0)
            self._stop(name)
            log.warning("  · %s : échec avec %s couches GPU", name, ngl)
        return None

    @property
    def managed(self) -> bool:
        return bool(settings.llama_server) and not settings.llm_url

    def _pre(self) -> list[str]:
        return [settings.llama_server, *settings.llama_args.split()]

    # ---------------------------------------------------------------- embeddings
    def start_embeddings(self) -> bool:
        if settings.embed_url:
            log.info("  · recherche sémantique : serveur externe %s", settings.embed_url)
            return True
        exe = settings.llama_server
        if not exe or not Path(exe).exists() or not Path(settings.embed_model).exists():
            log.error("Moteur d'IA introuvable. Relancez le script setup.")
            return False
        settings.embed_port = free_port(settings.embed_port)
        gpu = embeddings_on_gpu()
        # sur carte graphique, 4 emplacements traitent plusieurs fragments à la fois (plusieurs documents en
        # parallèle) ; sur processeur, cela n'accélère rien (mesuré) : un seul emplacement.
        slots = 4 if gpu else 1
        # sur processeur, l'indexation n'occupe qu'une partie des cœurs : le modèle de langage (fiches,
        # réponses du chat) garde de quoi travailler pendant qu'un gros document s'indexe
        threads = [] if gpu else ["-t", str(max(1, (os.cpu_count() or 2) // 4))]
        return self._start("embeddings", lambda ngl: [
            *self._pre(), "-m", settings.embed_model, "--embedding", "--pooling", "cls", *threads,
            "-c", str(2048 * slots), "-np", str(slots), "-b", "2048", "-ub", "2048", "-ngl", str(ngl),
            "--host", "127.0.0.1", "--port", str(settings.embed_port)], settings.embed_port,
            [99, 0] if gpu else [0]) is not None

    # ---------------------------------------------------------------- modèle de langage
    def start_llm(self, path: str, ctx: int) -> bool:
        if not self.managed:
            self.state, self.model_path = "pret", path
            return True
        if not Path(path).exists():
            self.state, self.message = "erreur", f"Fichier du modèle introuvable : {Path(path).name}"
            return False
        self.state, self.message, self.model_path = "chargement", "", path
        if settings.llm_port and not port_free(settings.llm_port):
            settings.llm_port = free_port(settings.llm_port)
        start = settings.llm_gpu_layers if settings.backend != "cpu" else 0
        attempts = sorted({start, min(start, 24), min(start, 12), 0}, reverse=True)
        ngl = self._start("llm", lambda n: [
            *self._pre(), "-m", path, "-c", str(ctx), "-ngl", str(n),
            "--jinja", "-np", "1", "--host", "127.0.0.1", "--port", str(settings.llm_port)],
            settings.llm_port, attempts)
        if ngl is None:
            self.state = "erreur"
            self.message = (f"Le modèle {Path(path).name} n'a pas pu démarrer (mémoire insuffisante ?). "
                            f"Détails : {settings.logs_dir / 'llm.log'}")
            return False
        self.gpu_layers = ngl
        self.state, self.message = "pret", ""
        return True

    def stop_llm(self) -> None:
        if self.managed:
            # attend la fin d'une génération en cours avant d'arrêter le moteur
            with llm.GEN_LOCK:
                self._stop("llm")
        self.state, self.model_path = "arrete", ""

    def switch(self, path: str | None, ctx: int, previous: tuple[str, int] | None, done) -> None:
        """Change de modèle en arrière-plan. path=None : arrête le moteur intégré (modèle d'un autre fournisseur).

        En cas d'échec, revient au modèle précédent pour ne pas laisser l'utilisateur sans IA.
        """
        def run() -> None:
            with self._switch:
                if self.managed:
                    self.state, self.message = "chargement", ""
                    # demande de l'utilisateur : une rédaction de résumé en cours s'interrompt (elle reprendra
                    # avec le nouveau modèle) au lieu de faire attendre le changement plusieurs minutes
                    llm.chat_started()
                    try:
                        with llm.GEN_LOCK:
                            self._stop("llm")
                    finally:
                        llm.chat_finished()
                if path is None:
                    self.state, self.model_path = "arrete", ""
                    done(True, "")
                    return
                if self.start_llm(path, ctx):
                    done(True, "")
                    return
                error = self.message
                if previous and previous[0] != path and self.start_llm(*previous):
                    self.message = error
                    done(False, error + " Le modèle précédent a été rechargé.")
                else:
                    done(False, error)

        threading.Thread(target=run, name="changement-modele", daemon=True).start()


engine = Engine()
