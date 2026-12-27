"""Fonctions d'aide pour setup.sh (Linux et macOS).

Lancé avec le Python installé par uv dans le dossier du projet ; uniquement la bibliothèque standard.
Usage : python setup_unix.py <commande> [arguments]
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

UA = {"User-Agent": "DocVault-setup"}
LO_BASE = "https://download.documentfoundation.org/libreoffice/stable/"


def log(msg: str, **kw) -> None:
    """Ligne du journal d'installation, précédée de l'heure."""
    print(f"[{time.strftime('%H:%M:%S')}]     {msg}", **kw)


def _get(url: str, timeout: int = 60) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def llama_url(patterns: list[str]) -> None:
    """Affiche l'URL de l'archive llama.cpp correspondant au premier motif trouvé.

    La « dernière » release GitHub de llama.cpp ne contient pas toujours de binaires : on parcourt donc
    les 40 dernières et on retient la plus récente qui contient l'archive voulue.
    """
    tag = os.environ.get("LLAMA_TAG", "").strip()
    if tag:
        releases = [json.loads(_get(f"https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/{tag}"))]
    else:
        releases = json.loads(_get("https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=40"))
    for rel in releases:
        if rel.get("draft") or rel.get("prerelease"):
            continue
        for pat in patterns:
            for a in rel.get("assets", []):
                if re.search(pat, a["name"]):
                    print(f"{rel['tag_name']}\t{a['browser_download_url']}")
                    return
    sys.exit(1)


def lo_latest() -> None:
    index = _get(LO_BASE).decode("utf-8", "replace")
    versions = re.findall(r'href="(\d+\.\d+\.\d+)/"', index)
    if not versions:
        sys.exit(1)
    print(max(versions, key=lambda v: tuple(int(x) for x in v.split("."))))


def sha256_of(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def check_sha(path: str, url_sha: str) -> None:
    """Compare le fichier à la somme SHA-256 publiée (fichier .sha256 du serveur de LibreOffice)."""
    expected = _get(url_sha).decode().split()[0].strip().lower()
    got = sha256_of(path)
    if got != expected:
        sys.exit(f"Somme de contrôle incorrecte pour {Path(path).name}")
    log("Somme de contrôle SHA-256 vérifiée.")


def _ar_members(data: bytes):
    """Lit une archive « ar » (format des paquets .deb) sans outil externe."""
    if not data.startswith(b"!<arch>\n"):
        raise ValueError("paquet .deb invalide")
    pos = 8
    while pos + 60 <= len(data):
        header = data[pos:pos + 60]
        name = header[:16].decode().strip().rstrip("/")
        size = int(header[48:58].decode().strip())
        pos += 60
        yield name, data[pos:pos + size]
        pos += size + (size % 2)


def extract_debs(archive: str, dest: str) -> None:
    """Extrait le contenu des paquets .deb d'une archive LibreOffice (…_deb.tar.gz), sans dpkg ni droits root."""
    out = Path(dest)
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    with tarfile.open(archive, "r:gz") as tar:
        for m in tar:
            if not (m.isfile() and m.name.endswith(".deb")):
                continue
            deb = tar.extractfile(m).read()
            for name, payload in _ar_members(deb):
                if name.startswith("data.tar"):
                    mode = {"data.tar.xz": "r:xz", "data.tar.gz": "r:gz", "data.tar.bz2": "r:bz2", "data.tar": "r:"}.get(name)
                    if mode is None:
                        raise ValueError(f"format non pris en charge : {name}")
                    with tarfile.open(fileobj=io.BytesIO(payload), mode=mode) as data:
                        for member in data:
                            try:  # liens hors du dossier (ex. /usr/bin/libreoffice) : inutiles, ignorés
                                data.extract(member, out, filter="tar")
                            except (tarfile.FilterError, OSError):
                                pass
                    n += 1
    if not n:
        sys.exit("Aucun paquet trouvé dans l'archive LibreOffice.")
    log(f"{n} paquets extraits.")


def models(profil: str, models_dir: str) -> None:
    """Télécharge et vérifie (SHA-256) le modèle du profil, les embeddings et l'OCR. Écrit les chemins dans un JSON."""
    root = Path(models_dir)
    cfg = json.loads((Path(__file__).parent / "models.json").read_text(encoding="utf-8"))

    def fetch(m: dict, sub: str | None = None) -> str:
        dest = (root / sub / m["fichier"]) if sub else root / m["fichier"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        tree = json.loads(_get(f"https://huggingface.co/api/models/{m['repo']}/tree/main"))
        sha = next((e["lfs"]["oid"] for e in tree if e["path"] == m["fichier"] and e.get("lfs")), None)

        def ok() -> bool:
            return dest.exists() and (sha is None or sha256_of(str(dest)) == sha)

        if ok():
            log(f"{m['nom']} : déjà présent et vérifié.")
        else:
            log(f"Téléchargement de {m['nom']} ({m['taille_go']} Go)…", flush=True)
            tmp = dest.with_suffix(dest.suffix + ".part")
            urllib.request.urlretrieve(f"https://huggingface.co/{m['repo']}/resolve/main/{m['fichier']}", tmp)
            tmp.replace(dest)
            if not ok():
                dest.unlink()
                sys.exit(f"Fichier corrompu : {m['fichier']}. Relancez l'installation.")
        return str(dest)

    p = cfg["profils"][profil]
    for m in cfg.get("ocr", []):
        fetch(m, "ocr/" + m["dossier"])
    res = {"llm_model": fetch(p), "llm_name": p["nom"], "llm_ctx": p["contexte"],
           "embed_model": fetch(cfg["embeddings"]), "ocr_dir": str(root / "ocr")}
    (root / "chemins.json").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")


def write_config(data_dir: str, models_dir: str) -> None:
    """Écrit data/config.json à partir des variables d'environnement préparées par setup.sh."""
    e = os.environ
    paths = json.loads((Path(models_dir) / "chemins.json").read_text(encoding="utf-8"))
    conf = {
        "llama_server": e["DV_LLAMA"], "llama_args": e.get("DV_LLAMA_ARGS", ""),
        **{k: paths[k] for k in ("llm_model", "llm_name", "llm_ctx", "embed_model", "ocr_dir")},
        "llm_gpu_layers": 0 if e.get("DV_BACKEND") == "cpu" else 99,
        "profile": e["DV_PROFIL"], "gpu_name": e.get("DV_GPU", ""), "backend": e.get("DV_BACKEND", "cpu"),
        "soffice": e.get("DV_SOFFICE", ""), "office_note": e.get("DV_OFFICE_NOTE", ""),
    }
    Path(data_dir, "config.json").write_text(json.dumps(conf, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    try:
        {"llama-url": lambda: llama_url(args), "lo-latest": lo_latest,
         "check-sha": lambda: check_sha(*args), "extract-debs": lambda: extract_debs(*args),
         "models": lambda: models(*args), "write-config": lambda: write_config(*args)}[cmd]()
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        sys.exit(f"{cmd} : {exc}")
