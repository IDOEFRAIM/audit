#!/usr/bin/env bash
# Backend du pilote : base et fichiers SEPARES de la base de développement (backend/data-pilot).
# Usage (depuis WSL) : bash pilot/run-backend.sh
set -euo pipefail
cd "$(dirname "$0")/../backend"
export FINPILOT_DATA_DIR="$PWD/data-pilot"
export FINPILOT_CORS_ORIGINS='["http://localhost:3001","http://127.0.0.1:3001"]'
export FINPILOT_LLM_TIMEOUT_S=60   # le LLM est facultatif : on ne bloque jamais la démonstration
mkdir -p "$FINPILOT_DATA_DIR"
PY="${FINPILOT_PY:-$HOME/.venvs/finpilot/bin}"
"$PY/alembic" upgrade head
exec "$PY/uvicorn" app.main:app --host 127.0.0.1 --port 8001
