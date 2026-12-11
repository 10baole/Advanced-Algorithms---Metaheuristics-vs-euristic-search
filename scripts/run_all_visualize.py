#!/usr/bin/env python3
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
subprocess.run([sys.executable, "scripts/run_all.py", *sys.argv[1:]], cwd=root, check=True)
subprocess.run([sys.executable, "scripts/compare_results.py"], cwd=root, check=True)
subprocess.run([sys.executable, "scripts/visualize.py"], cwd=root, check=True)
