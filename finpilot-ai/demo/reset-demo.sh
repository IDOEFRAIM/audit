#!/usr/bin/env bash
# REMISE À ZÉRO de l'environnement de démonstration : supprime UNIQUEMENT backend/data-demo (jamais data/ ni data-pilot/).
# Arrêter d'abord le serveur de démonstration. Usage (WSL) : bash demo/reset-demo.sh
set -euo pipefail
cd "$(dirname "$0")/../backend"
TARGET="$PWD/data-demo"
case "$TARGET" in */backend/data-demo) ;; *) echo "chemin inattendu : $TARGET" >&2; exit 1 ;; esac
if [ -d "$TARGET" ]; then rm -rf "$TARGET"; echo "supprimé : $TARGET"; fi
echo "Relancer : bash demo/run-demo.sh puis ~/.venvs/finpilot/bin/python demo/seed_demo.py --mode quick"
