#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PYTHON="${PYTHON:-python3}"

if [[ -x .venv/bin/python ]]; then
  PYTHON=".venv/bin/python"
fi

exec "$PYTHON" scripts/run_jps_benchmark.py "$@"
