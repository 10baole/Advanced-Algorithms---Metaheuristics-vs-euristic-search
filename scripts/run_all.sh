#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PYTHON="${PYTHON:-python3}"

if [[ -x .venv/bin/python ]]; then
  PYTHON=".venv/bin/python"
elif [[ -x .venv/Scripts/python.exe ]]; then
  PYTHON=".venv/Scripts/python.exe"
fi

if ! command -v "$PYTHON" >/dev/null 2>&1 && [[ ! -x "$PYTHON" ]]; then
  if command -v python >/dev/null 2>&1; then
    PYTHON="python"
  else
    echo "Python 3 is required to run the benchmarks." >&2
    exit 1
  fi
fi

if [[ $# -gt 1 ]] || { [[ $# -eq 1 ]] && [[ "$1" != "--quick" ]]; }; then
  echo "Usage: bash scripts/run_all.sh [--quick]" >&2
  exit 2
fi

args=()
if [[ $# -eq 1 ]]; then
  args=(--quick)
fi

echo "Running A* benchmark"
"$PYTHON" scripts/run_a_star_benchmark.py "${args[@]}"

echo "Running JPS benchmark"
"$PYTHON" scripts/run_jps_benchmark.py "${args[@]}"

echo "Running ACO benchmark"
"$PYTHON" scripts/run_aco_benchmark.py "${args[@]}"
