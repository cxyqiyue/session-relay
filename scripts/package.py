"""Deterministic allowlisted portable or local-Codex plugin packages."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from session_relay import __author__, __version__
from session_relay.core import RelayError, atomic_write, findings, linklike
from session_relay.integrity import expected_files, local_path
from session_relay.installer import MARKETPLACE_NAME, catalog_entry

HOMEPAGE = "https://blog.qyfy.kdns.fr"
REPOSITORY = "https://github.com/cxyqiyue/session-relay"
REPOSITORY_LINK = f"[仓库 ↗]({REPOSITORY})"


def check_details(manifest, native):
    interface = native.get("interface")
    if (not isinstance(interface, dict) or interface.get("developerName") != __author__
            or interface.get("category") != catalog_entry("./")["category"]
            or interface.get("websiteURL") != HOMEPAGE
            or any(m.get("homepage") != HOMEPAGE or m.get("repository") != REPOSITORY
                   for m in (manifest, native))):
        raise RelayError("Plugin manifests have unexpected developer, category or link metadata.")
    # Desktop has a website action, but no repository row. Keep the link label in Chinese.
    description = interface.get("longDescription")
    if not isinstance(description, str):
        raise RelayError("Plugin manifests need a description with a repository link.")
    body, _, link = description.rpartition("\n\n")
    visible = (body, interface.get("shortDescription"), interface.get("displayName"),
               manifest.get("description"), native.get("description"))
    if (link != REPOSITORY_LINK or any(not isinstance(t, str) or not t.strip() or "://" in t for t in visible)):
        raise RelayError("Plugin manifests must use a named repository link and no bare URLs.")


def build(surface, output):
    if surface not in {"portable", "codex-local"}:
        raise RelayError("Unsupported package surface.")
    files = [ROOT / p for p in ("plugin.json", "docs/PLUGIN_README.md", "docs/INSTALLATION.md", "pyproject.toml",
                                "scripts/relay.py", "scripts/install.py", "scripts/install_online.py", "docs/COMPATIBILITY.md", ".codex-plugin/plugin.json")]
    files += sorted((ROOT / "src/session_relay").glob("*.py"))
    files += [ROOT / "src/session_relay/windows_ui.ps1"]
    files += [ROOT / "skills/session-relay/SKILL.md"]
    if surface == "codex-local":
        files += [ROOT / "hooks/hooks.json"]
    content = {}
    for path in files:
        local_path(path)
        if linklike(path) or not path.is_file():
            raise RelayError("Package source is missing or is a symbolic link.")
        data = path.read_bytes()
        text = data.decode("utf-8").replace("\r\n", "\n")
        data = text.encode("utf-8")
        if findings(text):
            raise RelayError("Package privacy scan failed; inspect source locally.")
        name = path.relative_to(ROOT).as_posix()
        if name == "docs/PLUGIN_README.md":
            name = "README.md"
        content[name] = data
    # Only the isolated allowlisted bundle may offer its own root for installation.
    catalog = {"name": MARKETPLACE_NAME, "plugins": [catalog_entry("./")]}
    content[".agents/plugins/marketplace.json"] = (json.dumps(catalog, indent=2) + "\n").encode()
    manifest = json.loads(content["plugin.json"])
    native = json.loads(content[".codex-plugin/plugin.json"])
    project_version = re.search(r'(?m)^version = "([^"]+)"$', content["pyproject.toml"].decode())
    online_version = re.search(r'(?m)^VERSION = "([^"]+)"$', content["scripts/install_online.py"].decode())
    if (not project_version or not online_version
            or {manifest["version"], native["version"], project_version[1], online_version[1]} != {__version__}):
        raise RelayError("Package versions disagree; release stopped.")
    check_details(manifest, native)
    if (manifest.get("$schema") != "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
            or manifest.get("name") != "session-relay" or "skills" in manifest
            or set(manifest) != {"$schema", "name", "version", "description", "author", "extensions",
                                 "homepage", "repository"}
            or manifest.get("author") != {"name": __author__}
            or manifest.get("extensions") != {"com.openai": {k: native[k] for k in ("skills", "hooks", "interface")}}
            or native.get("hooks") != "./hooks/hooks.json"):
        raise RelayError("Plugin manifests disagree with the reviewed source registration.")
    if surface == "codex-local":
        hooks = json.loads(content["hooks/hooks.json"])["hooks"]
        if any(type(h.get("timeout")) is not int or not 1 <= h["timeout"] <= 3
               for group in hooks["SessionEnd"] for h in group["hooks"]):
            raise RelayError("SessionEnd hooks must fit the host's 3-second hard timeout.")
    if surface == "portable":
        manifest["extensions"]["com.openai"].pop("hooks")
        native.pop("hooks")
    content[".codex-plugin/plugin.json"] = (json.dumps(native, indent=2, ensure_ascii=False) + "\n").encode()
    content["plugin.json"] = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode()
    if set(content) != expected_files(surface):
        raise RelayError("Package sources disagree with the reviewed inventory.")
    inventory = {"schema": 1, "version": __version__, "surface": surface,
                 "files": {n: hashlib.sha256(data).hexdigest() for n, data in sorted(content.items())}}
    content["SESSION_RELAY_FILES.json"] = (json.dumps(inventory, indent=2, sort_keys=True) + "\n").encode()
    output = local_path(output)
    output.mkdir(parents=True, exist_ok=True)
    target = output / ("session-relay-" + __version__ + "-" + surface + ".zip")
    if linklike(output) or linklike(target):
        raise RelayError("Refusing a linked package output.")
    descriptor, temporary = tempfile.mkstemp(dir=output, suffix=".zip")
    os.close(descriptor)
    try:
        # Store bytes verbatim: zlib implementations need not emit identical streams.
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_STORED) as archive:
            for name, data in sorted(content.items()):
                info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.create_version = 20
                info.extract_version = 20
                info.compress_type = zipfile.ZIP_STORED
                info.external_attr = 0o100644 << 16
                archive.writestr(info, data)
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    atomic_write(output / "install_online.py", content["scripts/install_online.py"].decode("utf-8"))
    sums = []
    artifacts = [*output.glob("session-relay-" + __version__ + "-*.zip"), output / "install_online.py"]
    for artifact in sorted(artifacts):
        if linklike(artifact):
            raise RelayError("Refusing a linked checksum input.")
        sums.append(hashlib.sha256(artifact.read_bytes()).hexdigest() + "  " + artifact.name)
    atomic_write(output / "SHA256SUMS", "\n".join(sums) + "\n")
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
