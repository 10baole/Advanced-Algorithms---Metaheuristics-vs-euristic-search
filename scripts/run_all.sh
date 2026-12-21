#!/usr/bin/env bash
set -eo pipefail  # Bash 3.2 treats empty arrays as unset under nounset.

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

# Selection and timeout apply to all runners. Only ACO repeats timed runs.
shared=()
aco=()
quick=false
while (($#)); do
  case "$1" in
    --quick) quick=true; shared+=("$1") ;;
    --output|--output=*) echo "Each runner needs its own output folder." >&2; exit 2 ;;
    --repeats)
      if (($# < 2)); then echo "--repeats requires a count" >&2; exit 2; fi
      repeats="$2"
      aco+=("$1" "$2")
      shift ;;
    --repeats=*) repeats="${1#*=}"; aco+=("$1") ;;
    *) shared+=("$1") ;;
  esac
  shift
done

# Reject an invalid ACO count before starting the other three studies.
if (( ${#aco[@]} )); then
  minimum=50
  if [[ "$quick" == true ]]; then minimum=1; fi
  if [[ ! "$repeats" =~ ^[0-9]+$ ]] || (( 10#$repeats < minimum )); then
    echo "ACO --repeats must be at least $minimum for this run." >&2
    exit 2
  fi
fi

"$PYTHON" scripts/run_a_star_benchmark.py "${shared[@]}"
"$PYTHON" scripts/run_jps_benchmark.py "${shared[@]}"
"$PYTHON" scripts/run_theta_benchmark.py "${shared[@]}"
"$PYTHON" scripts/run_aco_benchmark.py "${shared[@]}" "${aco[@]}"
