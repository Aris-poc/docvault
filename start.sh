#!/usr/bin/env bash
# DocVault - démarrage (Linux / macOS). Le lien à ouvrir s'affiche dans ce terminal.
ROOT="$(cd "$(dirname "$0")" && pwd)"
[ -x "$ROOT/.venv/bin/python" ] || { echo "DocVault n'est pas installé : lancez d'abord ./setup.sh"; exit 1; }
exec "$ROOT/.venv/bin/python" -m docvault "$@"
