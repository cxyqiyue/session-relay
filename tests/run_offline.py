"""Run all tests with inherited network/application process denial."""
import os
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
environment = os.environ.copy()
environment["PYTHONPATH"] = str(root / "tests/offline_guard")
environment["PYTHONDONTWRITEBYTECODE"] = "1"
raise SystemExit(subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                               cwd=root, env=environment, check=False).returncode)
