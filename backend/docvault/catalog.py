"""Catalogue des modèles proposés et estimation de ce que le poste peut faire tourner.

L'estimation reste indicative : elle compare la mémoire nécessaire au modèle (fichier + mémoire de travail)
à la mémoire de la carte graphique et à la mémoire vive du poste.
"""
from __future__ import annotations

import ctypes
import json
import os
import platform
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from .config import ROOT, settings

MODELS_JSON = ROOT / "scripts" / "models.json"


def models_dir() -> Path:
    if settings.models_dir:
        return Path(settings.models_dir)
    if settings.llm_model:
        return Path(settings.llm_model).parent
    return ROOT / "models"


@lru_cache(maxsize=1)
def _raw() -> dict:
    return json.loads(MODELS_JSON.read_text(encoding="utf-8"))


def catalog() -> list[dict]:
    return list(_raw().get("catalogue", []))


def embeddings_file() -> str:
    return _raw()["embeddings"]["fichier"]


def by_file(name: str) -> dict | None:
    return next((e for e in catalog() if e["fichier"] == name), None)


def by_id(cid: str) -> dict | None:
    return next((e for e in catalog() if e["id"] == cid), None)


# ------------------------------------------------------------------ matériel

def _ram_total_go() -> float:
    try:
        if sys.platform == "win32":
            class MS(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = MS()
            m.dwLength = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))  # type: ignore[attr-defined]
            return m.ullTotalPhys / 1024 ** 3
        if sys.platform == "darwin":
            out = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=5).stdout
            return int(out.strip()) / 1024 ** 3
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) / 1024 ** 2
    except Exception:  # noqa: BLE001
        pass
    return 8.0


def _nvidia() -> tuple[str, float] | None:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        out = subprocess.run([exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10, creationflags=flags).stdout
        name, mem = out.strip().splitlines()[0].rsplit(",", 1)
        return name.strip(), float(mem) / 1024
    except Exception:  # noqa: BLE001
        return None


@lru_cache(maxsize=1)
def hardware() -> dict:
    ram = round(_ram_total_go(), 1)
    hw = {"ram_go": ram, "gpu": settings.gpu_name or None, "vram_go": 0.0, "type": "cpu",
          "systeme": {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")}
    if os.environ.get("DOCVAULT_FAKE_HW"):        # tests : {"ram_go": 16, "type": "nvidia", "vram_go": 4}
        hw.update(json.loads(os.environ["DOCVAULT_FAKE_HW"]))
        return hw
    backend = (settings.backend or "").lower()
    if sys.platform == "darwin" and platform.machine() == "arm64" and backend != "cpu":
        hw.update(type="apple", gpu=hw["gpu"] or "Apple Silicon (mémoire unifiée)")
    elif backend != "cpu" and (nv := _nvidia()):
        hw.update(type="nvidia", gpu=nv[0], vram_go=round(nv[1], 1))
    elif backend == "vulkan":
        hw.update(type="vulkan")
    return hw


# ------------------------------------------------------------------ estimation

def need_go(entry: dict) -> float:
    """Mémoire nécessaire : fichier + cache de contexte + marge."""
    return round(entry["taille_go"] + (0.8 if entry.get("contexte", 8192) <= 8192 else 1.5) + 0.4, 1)


def evaluate(entry: dict, hw: dict | None = None) -> dict:
    """niveau : rapide | correct | lent | trop_lourd, avec une phrase d'explication."""
    hw = hw or hardware()
    need = need_go(entry)
    ram, vram, kind = hw["ram_go"], hw["vram_go"], hw["type"]
    active = entry.get("actifs_md", entry.get("parametres_md", 4))
    free_ram = ram - 3.5          # système, navigateur, DocVault et modèle de recherche (≈ 3,5 Go)

    if kind == "apple":
        usable = ram * 0.7          # part de la mémoire unifiée utilisable par la puce graphique
        if need <= usable:
            return {"niveau": "rapide", "texte": f"Tient dans la mémoire de la puce ({need} Go sur {usable:.0f} Go utilisables)."}
        return {"niveau": "trop_lourd", "texte": f"Demande {need} Go ; ce Mac en offre environ {usable:.0f} au modèle."}
    if kind == "nvidia" and vram:
        if need <= vram - 0.5:       # marge : affichage et autres applications utilisent aussi la carte
            return {"niveau": "rapide", "texte": f"Tient entièrement sur la carte graphique ({need} Go sur {vram:g} Go)."}
        if need <= vram + free_ram:
            lvl = "correct" if (entry.get("moe") or need <= vram * 1.5) else "lent"
            return {"niveau": lvl, "texte": f"Demande {need} Go : réparti entre la carte ({vram:g} Go) et la mémoire vive, donc plus lent."}
        return {"niveau": "trop_lourd", "texte": f"Demande {need} Go ; carte de {vram:g} Go et {ram:g} Go de mémoire vive."}
    # processeur seul (ou carte AMD/Intel de capacité inconnue)
    if need > free_ram:
        return {"niveau": "trop_lourd", "texte": f"Demande {need} Go de mémoire vive ; ce poste en a {ram:g} Go au total."}
    where = "sur le processeur" if kind == "cpu" else "avec la carte graphique (capacité inconnue)"
    if active <= 3.5:
        return {"niveau": "correct", "texte": f"Fonctionne {where} ; réponses en quelques dizaines de secondes."}
    if active <= 5:
        return {"niveau": "lent", "texte": f"Fonctionne {where}, mais lentement (une minute ou plus par réponse)."}
    return {"niveau": "lent", "texte": f"Fonctionne {where}, mais très lentement (plusieurs minutes par réponse)."}


_ORDER = {"rapide": 0, "correct": 1, "lent": 2, "trop_lourd": 3}


def recommended(hw: dict | None = None) -> str | None:
    """Le modèle le plus capable qui reste confortable sur ce poste."""
    hw = hw or hardware()
    ev = [(e, evaluate(e, hw)["niveau"]) for e in catalog()]
    for level in ("rapide", "correct"):
        ok = [e for e, n in ev if n == level]
        if ok:
            # le plus capable ; à qualité égale, le plus rapide (moins de paramètres actifs)
            return max(ok, key=lambda e: (e.get("rang_qualite", 0), -e.get("actifs_md", 0)))["id"]
    return min(catalog(), key=lambda e: e["taille_go"])["id"] if catalog() else None


def disk_free_go(path: Path | None = None) -> float:
    p = path or models_dir()
    p.mkdir(parents=True, exist_ok=True)
    return round(shutil.disk_usage(p).free / 1024 ** 3, 1)
