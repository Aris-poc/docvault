#!/usr/bin/env bash
# DocVault - installation Linux et macOS.
# Tout est installé dans le dossier du projet, sans droits administrateur.
# Internet est nécessaire pendant l'installation uniquement ; ensuite, plus rien ne sort du poste.
#
# Usage : ./setup.sh [options]
#   --profil leger|equilibre|qualite   modèle d'IA (défaut : choisi selon la machine)
#   --backend cuda|vulkan|metal|cpu    moteur de calcul (défaut : automatique)
#   --sans-office                      ne pas installer LibreOffice
#   --avec-office                      installer LibreOffice même si le poste semble trop juste (RAM, disque)
#   --no-start                         ne pas démarrer DocVault à la fin
# Variables utiles : LLAMA_SERVER=/chemin/llama-server (moteur déjà installé), LLAMA_TAG=b1234 (version précise),
#                    LLAMA_URL=https://… (archive llama.cpp précise, avec --backend)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
RT="$ROOT/runtime"; MODELS="$ROOT/models"; DATA="$ROOT/data"
mkdir -p "$RT" "$MODELS" "$DATA/logs"
LOG="$DATA/logs/setup.log"
exec 3>&1 4>&2
exec > >(tee -a "$LOG") 2>&1
echo "Installation lancée le $(date '+%d/%m/%Y à %H:%M:%S')"

PROFIL="${PROFIL:-}"; BACKEND="${BACKEND:-auto}"; SANS_OFFICE="${SANS_OFFICE:-}"; AVEC_OFFICE="${AVEC_OFFICE:-}"; NO_START="${NO_START:-}"
while [ $# -gt 0 ]; do
  case "$1" in
    --profil) PROFIL="$2"; shift ;;
    --backend) BACKEND="$2"; shift ;;
    --sans-office) SANS_OFFICE=1 ;;
    --avec-office) AVEC_OFFICE=1 ;;
    --no-start) NO_START=1 ;;
    -h|--help) sed -n '2,14p' "$0"; exit 0 ;;
    *) echo "Option inconnue : $1 (voir ./setup.sh --help)"; exit 1 ;;
  esac
  shift
done

# Horodatage : chaque ligne porte l'heure, chaque étape sa durée, et un récapitulatif termine le journal.
T0=$(date +%s); STEP_N=(); STEP_NOM=(); STEP_DEB=(); STEP_DUR=()
now() { date +%H:%M:%S; }
hms() { date -d "@$1" +%H:%M:%S 2>/dev/null || date -r "$1" +%H:%M:%S; }   # GNU (Linux) ou BSD (macOS)
duree() { if [ "$1" -lt 60 ]; then printf '%d s' "$1"; else printf '%d min %02d s' $(($1 / 60)) $(($1 % 60)); fi; }
end_step() {
  local i=$((${#STEP_N[@]} - 1))
  [ "$i" -ge 0 ] && [ -z "${STEP_DUR[$i]:-}" ] || return 0
  STEP_DUR[$i]=$(( $(date +%s) - STEP_DEB[$i] ))
  printf '\033[90m[%s]     Étape %s %s après %s\033[0m\n' "$(now)" "${STEP_N[$i]}" "${1:-terminée}" "$(duree "${STEP_DUR[$i]}")"
}
recap() {
  end_step "${1:-terminée}"
  printf '\nRécapitulatif (début, durée, étape) :\n'
  local i
  for i in "${!STEP_N[@]}"; do
    printf '    %s  [%s]  %-11s %s\n' "$(hms "${STEP_DEB[$i]}")" "${STEP_N[$i]}" "$(duree "${STEP_DUR[$i]}")" "${STEP_NOM[$i]}"
  done
  printf '    Durée totale : %s (de %s à %s)\n' "$(duree $(( $(date +%s) - T0 )))" "$(hms "$T0")" "$(now)"
}
say()  {
  end_step
  STEP_N+=("$1"); STEP_NOM+=("$2"); STEP_DEB+=("$(date +%s)"); STEP_DUR+=("")
  printf '\n\033[36m[%s] [%s] %s\033[0m\n' "$(now)" "$1" "$2"
}
info() { printf '[%s]     %s\n' "$(now)" "$*"; }
warn() { printf '[%s]     \033[33mATTENTION : %s\033[0m\n' "$(now)" "$*"; }
fail() { printf '\n\033[31m[%s] ERREUR : %s\033[0m\n' "$(now)" "$*"; recap interrompue; printf '    Journal complet : %s\n' "$LOG"; exit 1; }
free_go() { df -Pk "$ROOT" | awk 'NR==2 { printf "%.1f", $4/1048576 }'; }
fr() { printf '%s' "${1/./,}"; }                                 # 6.8 -> 6,8
ge() { awk -v a="$1" -v b="$2" 'BEGIN { exit !(a >= b) }'; }   # comparaison de décimaux

echo "================================================================"
echo "  Installation de DocVault (IA documentaire 100 % locale)"
echo "  $(date '+%d/%m/%Y %H:%M')  -  dossier : $ROOT"
echo "================================================================"

# ------------------------------------------------------------------ 1. Contrôles
say "1/7" "Vérification du poste"
OS="$(uname -s)"; ARCH="$(uname -m)"
case "$OS" in
  Linux)  RAM_GO="$(awk '/MemTotal/ { printf "%.1f", $2/1048576 }' /proc/meminfo)" ;;
  Darwin) RAM_GO="$(awk -v b="$(sysctl -n hw.memsize)" 'BEGIN { printf "%.1f", b/1073741824 }')" ;;
  *) fail "Système non pris en charge : $OS (Linux, macOS ou Windows avec setup.cmd)." ;;
esac
RAM_GO="${DOCVAULT_RAM_GO:-$RAM_GO}"   # (tests : simuler un poste modeste)
case "$ARCH" in x86_64|amd64) ARCH=x64 ;; aarch64|arm64) ARCH=arm64 ;; *) fail "Processeur non pris en charge : $ARCH" ;; esac
FREE="$(free_go)"
info "Système : $OS $ARCH"
info "Mémoire vive : $(fr "$RAM_GO") Go"
info "Espace libre : $(fr "$FREE") Go"
ge "$FREE" 10 || fail "Au moins 10 Go d'espace libre sont nécessaires (modèles d'IA)."
ge "$RAM_GO" 7.5 || warn "Moins de 8 Go de RAM : DocVault sera lent."
for c in curl tar; do command -v "$c" >/dev/null 2>&1 || fail "La commande « $c » est introuvable."; done

# ------------------------------------------------------------------ 2. Python
say "2/7" "Python et bibliothèques (installés dans le dossier du projet)"
if [ -x "$RT/uv/uv" ]; then UV="$RT/uv/uv"
elif command -v uv >/dev/null 2>&1; then UV="$(command -v uv)"
else
  mkdir -p "$RT/uv"
  curl -LsSf https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL="$RT/uv" INSTALLER_NO_MODIFY_PATH=1 sh >/dev/null
  UV="$RT/uv/uv"
fi
export UV_PYTHON_INSTALL_DIR="$RT/python" UV_PROJECT_ENVIRONMENT="$ROOT/.venv" UV_CACHE_DIR="$RT/uv-cache"
(cd "$ROOT" && "$UV" sync --frozen --no-dev --python "${DOCVAULT_PYTHON:-3.12}" --quiet) || fail "Installation des bibliothèques Python impossible."
PY="$ROOT/.venv/bin/python"
HELP="$ROOT/scripts/setup_unix.py"
info "Python : $("$PY" --version)"

# ------------------------------------------------------------------ 3. Matériel et profil
say "3/7" "Matériel et choix du modèle"
GPU=""; VRAM=0; GPUKIND=none
if [ "$OS" = Darwin ]; then
  if [ "$ARCH" = arm64 ]; then
    GPU="$(sysctl -n machdep.cpu.brand_string 2>/dev/null || echo 'Apple Silicon') (mémoire unifiée)"; GPUKIND=metal
  fi
else
  if command -v nvidia-smi >/dev/null 2>&1 && LINE="$(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits 2>/dev/null | head -1)" && [ -n "$LINE" ]; then
    GPU="$(echo "${LINE%,*}" | xargs)"; VRAM="$(echo "${LINE##*,}" | xargs)"; GPUKIND=nvidia
  elif ls /dev/dri/renderD* >/dev/null 2>&1 && { ldconfig -p 2>/dev/null | grep -q 'libvulkan\.so\.1' || ls /usr/lib*/libvulkan.so.1 /usr/lib/*/libvulkan.so.1 >/dev/null 2>&1; }; then
    GPU="$( (lspci 2>/dev/null | grep -Ei 'vga|3d|display' | head -1 | sed 's/^.*: //') || true)"; GPU="${GPU:-carte graphique compatible Vulkan}"; GPUKIND=vulkan
  fi
fi
if [ "$VRAM" -gt 0 ]; then info "Carte graphique : $GPU ($VRAM Mo)"; else info "Carte graphique : ${GPU:-aucune détectée (calcul sur le processeur)}"; fi
if [ -z "$PROFIL" ]; then
  if [ "$GPUKIND" = nvidia ] && [ "$VRAM" -ge 10000 ]; then PROFIL=qualite
  elif [ "$GPUKIND" = nvidia ] && [ "$VRAM" -ge 6000 ]; then PROFIL=equilibre
  elif [ "$GPUKIND" = metal ] && ge "$RAM_GO" 32; then PROFIL=qualite
  elif [ "$GPUKIND" = metal ] && ge "$RAM_GO" 16; then PROFIL=equilibre
  else PROFIL=leger; fi
fi
case "$PROFIL" in leger|equilibre|qualite) ;; *) fail "Profil inconnu : $PROFIL" ;; esac
info "Profil retenu : $PROFIL"

# ------------------------------------------------------------------ 4. llama.cpp
say "4/7" "Moteur d'IA llama.cpp"
LLAMA="${LLAMA_SERVER:-}"; LLAMA_ARGS=""; USED_BACKEND=cpu; TAB="$(printf '\t')"

find_server() {  # $1 = dossier ; affiche « chemin<TAB>arguments »
  local s
  s="$(find "$1" -type f -name llama-server 2>/dev/null | head -1)"
  if [ -n "$s" ]; then printf '%s\t\n' "$s"; return 0; fi
  s="$(find "$1" -type f -name llama 2>/dev/null | head -1)"   # versions récentes : programme unique « llama serve »
  if [ -n "$s" ]; then printf '%s\tserve\n' "$s"; return 0; fi
  return 1
}
engine_ok() {  # $1 = programme, $2 = arguments, $3 = backend attendu
  local dir out
  dir="$(dirname "$1")"; chmod +x "$1" 2>/dev/null || true
  out="$(LD_LIBRARY_PATH="$dir${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" "$1" $2 --list-devices 2>&1)" || \
  out="$(LD_LIBRARY_PATH="$dir${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" "$1" $2 --version 2>&1)" || return 1
  case "$3" in
    cuda)   echo "$out" | grep -qi cuda ;;
    vulkan) echo "$out" | grep -qi vulkan ;;
    metal)  echo "$out" | grep -qiE 'metal|mtl' ;;
    *)      return 0 ;;
  esac
}
pattern_for() {
  case "$OS-$1" in
    Linux-cuda)   echo "-bin-ubuntu-[^/]*cuda[^/]*12[^/]*-$ARCH\\.(tar\\.gz|zip)\$" ;;
    Linux-vulkan) echo "-bin-ubuntu-vulkan-$ARCH\\.(tar\\.gz|zip)\$" ;;
    Linux-cpu)    echo "-bin-ubuntu-$ARCH\\.(tar\\.gz|zip)\$" ;;
    Darwin-metal|Darwin-cpu) echo "-bin-macos-$ARCH\\.(tar\\.gz|zip)\$" ;;
  esac
}

if [ -n "$LLAMA" ]; then
  [ -x "$LLAMA" ] || fail "LLAMA_SERVER ne désigne pas un programme : $LLAMA"
  case "$(basename "$LLAMA")" in llama) LLAMA_ARGS=serve ;; esac
  USED_BACKEND="${BACKEND/auto/cpu}"; [ "$GPUKIND" != none ] && [ "$BACKEND" = auto ] && USED_BACKEND="$GPUKIND"
  [ "$USED_BACKEND" = nvidia ] && USED_BACKEND=cuda
  info "Moteur fourni : $LLAMA"
else
  if [ "$BACKEND" != auto ]; then CANDIDATES="$BACKEND"
  else
    case "$GPUKIND" in
      nvidia) CANDIDATES="cuda vulkan cpu" ;;
      vulkan) CANDIDATES="vulkan cpu" ;;
      metal)  CANDIDATES="metal" ;;
      *)      CANDIDATES="cpu" ;;
    esac
  fi
  for b in $CANDIDATES; do
    dir="$RT/llama/$b"
    if hit="$(find_server "$dir")" && engine_ok "${hit%%"$TAB"*}" "${hit#*"$TAB"}" "$b"; then
      LLAMA="${hit%%"$TAB"*}"; LLAMA_ARGS="${hit#*"$TAB"}"; USED_BACKEND="$b"; info "Déjà installé ($b) : $LLAMA"; break
    fi
    pat="$(pattern_for "$b")"; [ -n "$pat" ] || { warn "Moteur « $b » non disponible pour $OS."; continue; }
    if [ -n "${LLAMA_URL:-}" ]; then res="(archive indiquée)${TAB}$LLAMA_URL"
    elif ! res="$("$PY" -I "$HELP" llama-url "$pat")"; then warn "Aucune archive llama.cpp « $b » trouvée pour $OS $ARCH (GitHub injoignable ?)."; continue; fi
    tag="${res%%"$TAB"*}"; url="${res#*"$TAB"}"
    info "llama.cpp $tag ($b) : téléchargement…"
    rm -rf "$dir"; mkdir -p "$dir"; arc="$dir/$(basename "$url")"
    if ! curl -fL --retry 3 -C - -o "$arc" "$url" --progress-bar; then warn "Téléchargement impossible."; continue; fi
    case "$arc" in *.zip) "$PY" -I -m zipfile -e "$arc" "$dir" ;; *) tar -xzf "$arc" -C "$dir" ;; esac
    rm -f "$arc"
    if [ "$OS" = Darwin ]; then xattr -dr com.apple.quarantine "$dir" 2>/dev/null || true; fi
    if hit="$(find_server "$dir")" && engine_ok "${hit%%"$TAB"*}" "${hit#*"$TAB"}" "$b"; then
      LLAMA="${hit%%"$TAB"*}"; LLAMA_ARGS="${hit#*"$TAB"}"; USED_BACKEND="$b"; info "Moteur opérationnel ($b)."; break
    fi
    warn "Le moteur « $b » ne fonctionne pas sur ce poste (pilote absent ?). Essai suivant."
    [ "$b" = cuda ] && info "Pour CUDA, un pilote NVIDIA récent est nécessaire (nvidia-smi doit fonctionner)."
  done
  [ -n "$LLAMA" ] || fail "Le moteur llama.cpp n'a pas pu être installé. Indiquez un moteur existant avec LLAMA_SERVER=/chemin/llama-server."
fi
info "Moteur retenu : $LLAMA ${LLAMA_ARGS:+($LLAMA_ARGS) }- calcul : $USED_BACKEND"

# ------------------------------------------------------------------ 5. Modèles
say "5/7" "Modèles d'IA et OCR (une seule fois ; vérifiés par SHA-256)"
"$PY" -I "$HELP" models "$PROFIL" "$MODELS" || fail "Téléchargement des modèles impossible. Relancez ./setup.sh : les fichiers déjà téléchargés seront conservés."

# ------------------------------------------------------------------ 6. LibreOffice
say "6/7" "LibreOffice (conversions Word, Excel, PowerPoint et HTML vers PDF)"
SOFFICE=""; OFFICE_NOTE=""
LO_DIR="$RT/libreoffice"
lo_find() {
  find "$LO_DIR" \( -path '*/program/soffice' -o -path '*/Contents/MacOS/soffice' \) -type f 2>/dev/null | head -1
}
SOFFICE="$(lo_find || true)"
if [ -z "$SOFFICE" ]; then
  for c in "$(command -v soffice 2>/dev/null || true)" "$(command -v libreoffice 2>/dev/null || true)" \
           "/Applications/LibreOffice.app/Contents/MacOS/soffice" "$HOME/Applications/LibreOffice.app/Contents/MacOS/soffice"; do
    if [ -n "$c" ] && [ -x "$c" ]; then SOFFICE="$c"; info "LibreOffice déjà présent sur le poste : $c"; break; fi
  done
fi
if [ -z "$SOFFICE" ]; then
  FREE="$(free_go)"
  if [ -n "$SANS_OFFICE" ]; then
    OFFICE_NOTE="Non installé à la demande de l'utilisateur (option --sans-office)."
  elif [ -z "$AVEC_OFFICE" ] && ! ge "$RAM_GO" 7.5; then   # un poste « 8 Go » en déclare souvent un peu moins
    OFFICE_NOTE="Non installé : ce poste a $(fr "$RAM_GO") Go de mémoire vive ; avec moins de 8 Go, LibreOffice ralentirait trop le modèle d'IA."
  elif [ -z "$AVEC_OFFICE" ] && ! ge "$FREE" 3; then
    OFFICE_NOTE="Non installé : il ne restait que $(fr "$FREE") Go d'espace libre, LibreOffice en demande environ 3."
  else
    if LO_VER="$("$PY" -I "$HELP" lo-latest)"; then
      case "$OS-$ARCH" in
        Linux-x64)    LO_FILE="LibreOffice_${LO_VER}_Linux_x86-64_deb.tar.gz"; LO_PATH="deb/x86_64" ;;
        Linux-arm64)  LO_FILE="LibreOffice_${LO_VER}_Linux_aarch64_deb.tar.gz"; LO_PATH="deb/aarch64" ;;
        Darwin-arm64) LO_FILE="LibreOffice_${LO_VER}_MacOS_aarch64.dmg"; LO_PATH="mac/aarch64" ;;
        Darwin-x64)   LO_FILE="LibreOffice_${LO_VER}_MacOS_x86-64.dmg"; LO_PATH="mac/x86_64" ;;
      esac
      LO_URL="https://download.documentfoundation.org/libreoffice/stable/$LO_VER/$LO_PATH/$LO_FILE"
      info "Téléchargement de LibreOffice $LO_VER (200 à 400 Mo)…"
      mkdir -p "$LO_DIR"
      if curl -fL --retry 3 -C - -o "$RT/$LO_FILE" "$LO_URL" --progress-bar && "$PY" -I "$HELP" check-sha "$RT/$LO_FILE" "$LO_URL.sha256"; then
        info "Extraction (quelques minutes)…"
        if [ "$OS" = Linux ]; then
          "$PY" -I "$HELP" extract-debs "$RT/$LO_FILE" "$LO_DIR" || true
        else
          MNT="$RT/lo-mnt"; mkdir -p "$MNT"
          if hdiutil attach -nobrowse -readonly -noautoopen -mountpoint "$MNT" "$RT/$LO_FILE" >/dev/null; then
            cp -R "$MNT/LibreOffice.app" "$LO_DIR/" || true
            hdiutil detach "$MNT" -quiet || hdiutil detach "$MNT" -force -quiet || true
            xattr -dr com.apple.quarantine "$LO_DIR/LibreOffice.app" 2>/dev/null || true
          fi
        fi
        rm -f "$RT/$LO_FILE"
        SOFFICE="$(lo_find || true)"
        [ -n "$SOFFICE" ] || OFFICE_NOTE="L'extraction de LibreOffice a échoué pendant l'installation (voir data/logs/setup.log)."
      else
        rm -f "$RT/$LO_FILE"
        OFFICE_NOTE="Le téléchargement de LibreOffice a échoué pendant l'installation (connexion ?). Relancez ./setup.sh pour réessayer."
      fi
    else
      OFFICE_NOTE="La version de LibreOffice à télécharger n'a pas pu être déterminée (connexion ?). Relancez ./setup.sh pour réessayer."
    fi
  fi
fi
if [ -n "$SOFFICE" ]; then
  T="$RT/lo-test"; rm -rf "$T"; mkdir -p "$T"; printf 'DocVault : test de conversion\n' > "$T/test.txt"
  "$PY" -I -c 'import subprocess,sys; subprocess.run(sys.argv[1:], timeout=180, capture_output=True)' \
     "$SOFFICE" "-env:UserInstallation=file://$T/profil" --headless --norestore --convert-to pdf --outdir "$T" "$T/test.txt" || true
  if [ -f "$T/test.pdf" ]; then
    info "LibreOffice opérationnel : $SOFFICE"
  else
    warn "LibreOffice est présent mais la conversion de test a échoué (bibliothèques système manquantes ?)."
    OFFICE_NOTE="LibreOffice est présent mais la conversion de test a échoué pendant l'installation (voir data/logs/setup.log)."
    SOFFICE=""
  fi
  rm -rf "$T"
fi
if [ -z "$SOFFICE" ]; then
  warn "$OFFICE_NOTE"
  info "Conséquence : la conversion Word, Excel, PowerPoint ou HTML vers PDF sera indisponible. Tout le reste fonctionne"
  info "(IA, OCR, éditeur, compression, protection, conversions depuis un PDF). L'application l'indique là où c'est utile."
fi

# ------------------------------------------------------------------ 7. Configuration
say "7/7" "Configuration"
DV_LLAMA="$LLAMA" DV_LLAMA_ARGS="$LLAMA_ARGS" DV_BACKEND="$USED_BACKEND" DV_PROFIL="$PROFIL" DV_GPU="$GPU" \
DV_SOFFICE="$SOFFICE" DV_OFFICE_NOTE="$OFFICE_NOTE" "$PY" -I "$HELP" write-config "$DATA" "$MODELS" || fail "Écriture de la configuration impossible."
chmod +x "$ROOT/start.sh" 2>/dev/null || true
info "Configuration écrite dans data/config.json"
recap
printf '\n\033[32m[%s] Installation terminée.\033[0m\n' "$(now)"
info "Pour démarrer DocVault plus tard : ./start.sh"
info "Journal de l'installation : data/logs/setup.log"

if [ -z "$NO_START" ]; then
  printf '\n\033[36mDémarrage de DocVault…\033[0m\n'
  exec 1>&3 2>&4 3>&- 4>&-
  exec "$ROOT/start.sh"
fi
