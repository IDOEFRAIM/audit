#!/usr/bin/env bash
# Backend de DÉMONSTRATION : base et fichiers SÉPARÉS (backend/data-demo), port 8021, mode démonstration, accessible
# uniquement depuis cette machine (127.0.0.1). Usage (WSL) : bash demo/run-demo.sh
set -euo pipefail
cd "$(dirname "$0")/../backend"
export FINPILOT_DATA_DIR="$PWD/data-demo"
export FINPILOT_DEMO_MODE=true
export FINPILOT_CORS_ORIGINS='["http://localhost:3021","http://127.0.0.1:3021"]'
mkdir -p "$FINPILOT_DATA_DIR"
PY="${FINPILOT_PY:-$HOME/.venvs/finpilot/bin}"
"$PY/alembic" upgrade head
exec "$PY/uvicorn" app.main:app --host 127.0.0.1 --port 8021
