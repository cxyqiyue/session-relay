"""Install an extracted local bundle without pip or network access."""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from session_relay.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["install", *sys.argv[1:]]))
