"""Deterministic allowlisted portable or local-Codex plugin packages."""
import argparse
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from session_relay.core import RelayError, findings


def build(surface, output):
    if surface not in {"portable", "codex-local"}:
        raise RelayError("Unsupported package surface.")
    files = [ROOT / p for p in ("plugin.json", "docs/PLUGIN_README.md", "pyproject.toml",
                                "scripts/relay.py", "docs/COMPATIBILITY.md")]
    files += sorted((ROOT / "src/session_relay").glob("*.py"))
    files += [ROOT / "skills/session-relay/SKILL.md"]
    if surface == "codex-local":
        files += [ROOT / "integrations/codex/hooks.json"]
    content = {}
    for path in files:
        if path.is_symlink() or not path.is_file():
            raise RelayError("Package source is missing or is a symbolic link.")
        data = path.read_bytes()
        text = data.decode("utf-8")
        if findings(text):
            raise RelayError("Package privacy scan failed; inspect source locally.")
        name = path.relative_to(ROOT).as_posix()
        if name == "docs/PLUGIN_README.md":
            name = "README.md"
        content["hooks/hooks.json" if name == "integrations/codex/hooks.json" else name] = data
    manifest = json.loads(content["plugin.json"])
    if surface == "codex-local":
        manifest["com.openai.codex"] = {"hooks": "./hooks/hooks.json"}
    content["plugin.json"] = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode()
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    target = output / ("session-relay-" + surface + ".zip")
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(content.items()):
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--surface", choices=["portable", "codex-local"], default="portable")
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    try:
        print(build(args.surface, args.output))
    except (RelayError, OSError, ValueError) as exc:
        print("Package build failed; inspect sources and output directory.", file=sys.stderr)
        raise SystemExit(1)
