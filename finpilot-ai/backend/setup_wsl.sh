#!/usr/bin/env bash
# Cree le venv hors de /mnt/c (rapide) et installe les dependances.
set -euo pipefail
VENV="${FINPILOT_VENV:-$HOME/.venvs/finpilot}"
PY="${PYTHON:-$HOME/miniforge3/bin/python}"
[ -x "$PY" ] || PY=python3
"$PY" -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade pip
"$VENV/bin/pip" install -q -e "$(dirname "$0")[dev]"
"$VENV/bin/python" --version
