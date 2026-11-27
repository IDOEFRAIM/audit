cd "$(dirname "$0")"
V=$HOME/.venvs/finpilot/bin
$V/pytest "$@" 2>&1 | tail -60; $V/ruff check . 2>&1 | tail -40; $V/mypy 2>&1 | tail -30
