#!/usr/bin/env bash
# DocVault - installation Linux / macOS (expérimental ; la cible principale est Windows : setup.cmd).
# Tout est installé dans le dossier du projet. Internet est nécessaire pendant l'installation uniquement.
#
# Variables utiles :
#   PROFIL=leger|equilibre|qualite   (défaut : automatique selon le GPU NVIDIA)
#   LLAMA_SERVER=/chemin/llama-server (utiliser un llama-server déjà installé)
#   NO_START=1                        (ne pas démarrer à la fin)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
RT="$ROOT/runtime"; MODELS="$ROOT/models"; DATA="$ROOT/data"
mkdir -p "$RT" "$MODELS" "$DATA"
say() { printf '\n\033[36m[%s] %s\033[0m\n' "$1" "$2"; }

say "1/5" "Python et bibliothèques"
if ! command -v uv >/dev/null 2>&1 && [ ! -x "$RT/uv/uv" ]; then
  mkdir -p "$RT/uv"
  curl -LsSf https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL="$RT/uv" sh
fi
UV="$(command -v uv || echo "$RT/uv/uv")"
export UV_PYTHON_INSTALL_DIR="$RT/python" UV_PROJECT_ENVIRONMENT="$ROOT/.venv"
(cd "$ROOT" && "$UV" sync --frozen --no-dev --python "${DOCVAULT_PYTHON:-3.12}")

say "2/5" "Matériel"
VRAM=0; GPU=""
if command -v nvidia-smi >/dev/null 2>&1; then
  IFS=, read -r GPU VRAM < <(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits | head -1) || true
  GPU="$(echo "$GPU" | xargs)"; VRAM="$(echo "${VRAM:-0}" | xargs)"
fi
echo "    GPU : ${GPU:-aucun}${GPU:+ ($VRAM Mo)}"
if [ -z "${PROFIL:-}" ]; then
  if [ "${VRAM:-0}" -ge 10000 ]; then PROFIL=qualite; elif [ "${VRAM:-0}" -ge 6000 ]; then PROFIL=equilibre; else PROFIL=leger; fi
fi
echo "    Profil : $PROFIL"

say "3/5" "Moteur llama.cpp"
if [ -z "${LLAMA_SERVER:-}" ]; then
  LLAMA_SERVER="$(find "$RT/llama" -name llama-server -type f 2>/dev/null | head -1 || true)"
  if [ -z "$LLAMA_SERVER" ]; then
    case "$(uname -s)" in
      Linux) PAT='bin-ubuntu-vulkan-x64\.(tar\.gz|zip)$'; command -v vulkaninfo >/dev/null 2>&1 || PAT='bin-ubuntu-x64\.(tar\.gz|zip)$' ;;
      Darwin) PAT='bin-macos-arm64\.(tar\.gz|zip)$' ;;
    esac
    URL="$(curl -fsSL -H 'User-Agent: DocVault-setup' https://api.github.com/repos/ggml-org/llama.cpp/releases/latest \
          | "$ROOT/.venv/bin/python" -c "import json,re,sys;a=[x['browser_download_url'] for x in json.load(sys.stdin)['assets'] if re.search(r'$PAT',x['name'])];print(a[0] if a else '')")"
    [ -n "$URL" ] || { echo "Archive llama.cpp introuvable. Indiquez LLAMA_SERVER=/chemin/llama-server."; exit 1; }
    mkdir -p "$RT/llama"; ARCH="$RT/llama/$(basename "$URL")"
    curl -fL -C - -o "$ARCH" "$URL"
    case "$ARCH" in *.zip) (cd "$RT/llama" && unzip -oq "$ARCH") ;; *) tar -xzf "$ARCH" -C "$RT/llama" ;; esac
    rm -f "$ARCH"
    LLAMA_SERVER="$(find "$RT/llama" -name llama-server -type f | head -1)"
  fi
fi
chmod +x "$LLAMA_SERVER"; echo "    $LLAMA_SERVER"

say "4/5" "Modèles d'IA"
"$ROOT/.venv/bin/python" - "$PROFIL" "$MODELS" "$DATA" "$LLAMA_SERVER" "$GPU" <<'PY'
import hashlib, json, sys, urllib.request
from pathlib import Path
profil, models, data, exe, gpu = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], sys.argv[5]
cfg = json.loads(Path(models.parent / "scripts" / "models.json").read_text(encoding="utf-8"))
def fetch(m, sub=None):
    dest = (models / sub / m["fichier"]) if sub else models / m["fichier"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    tree = json.load(urllib.request.urlopen(urllib.request.Request(
        f"https://huggingface.co/api/models/{m['repo']}/tree/main", headers={"User-Agent": "DocVault-setup"})))
    sha = next((e["lfs"]["oid"] for e in tree if e["path"] == m["fichier"] and e.get("lfs")), None)
    def ok():
        if not dest.exists(): return False
        h = hashlib.sha256()
        with open(dest, "rb") as f:
            for b in iter(lambda: f.read(1 << 22), b""): h.update(b)
        return sha is None or h.hexdigest() == sha
    if not ok():
        print(f"    Téléchargement de {m['nom']} ({m['taille_go']} Go)…", flush=True)
        urllib.request.urlretrieve(f"https://huggingface.co/{m['repo']}/resolve/main/{m['fichier']}", dest)
        if not ok():
            dest.unlink(); sys.exit(f"Fichier corrompu : {m['fichier']}")
    else:
        print(f"    {m['nom']} : déjà présent et vérifié.")
    return str(dest)
p = cfg["profils"][profil]
for m in cfg.get("ocr", []):
    fetch(m, "ocr/" + m["dossier"])
conf = {"llama_server": exe, "llm_model": fetch(p), "llm_name": p["nom"], "llm_ctx": p["contexte"],
        "llm_gpu_layers": 99 if gpu else 0, "embed_model": fetch(cfg["embeddings"]), "profile": profil, "gpu_name": gpu,
        "ocr_dir": str(models / "ocr")}
(data / "config.json").write_text(json.dumps(conf, indent=2, ensure_ascii=False), encoding="utf-8")
PY

command -v soffice >/dev/null 2>&1 || echo "    Conseil : installez LibreOffice (paquet libreoffice) pour les conversions Office et HTML."
say "5/5" "Terminé"
echo "    Pour démarrer plus tard : ./start.sh"
[ -n "${NO_START:-}" ] || exec "$ROOT/start.sh"
