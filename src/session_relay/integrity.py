"""Strict local bundle inventory checks; checksums are not signatures."""
import hashlib
import json
from pathlib import Path
import re

from . import __version__
from .core import RelayError, linklike, read_text

MAX_FILE = 2 * 1024 * 1024
INVENTORY = "SESSION_RELAY_FILES.json"
BASE_FILES = {
    "plugin.json", ".codex-plugin/plugin.json", ".agents/plugins/marketplace.json",
    "README.md", "docs/COMPATIBILITY.md", "docs/INSTALLATION.md", "pyproject.toml",
    "scripts/relay.py", "scripts/install.py", "scripts/install_online.py", "skills/session-relay/SKILL.md",
    *("src/session_relay/" + name + ".py" for name in
      ("__init__", "cli", "core", "hooks", "integrity", "installer", "preflight", "production", "ui", "lifecycle")),
    "src/session_relay/windows_ui.ps1",
}


def expected_files(surface):
    if surface not in {"portable", "codex-local"}:
        raise RelayError("不支持此安装包类型。")
    return BASE_FILES | ({"hooks/hooks.json"} if surface == "codex-local" else set())


def local_path(path):
    """Check the supplied path before resolving, including every ancestor."""
    path = Path(path).absolute()
    if ".." in path.parts or any(linklike(p) for p in (path, *path.parents)):
        raise RelayError("路径不能包含链接、重解析点或父目录跳转。")
    return path


def file_bytes(path):
    try:
        if linklike(path) or not path.is_file():
            raise RelayError("安装包中只能包含普通文件。")
        with path.open("rb") as stream:
            data = stream.read(MAX_FILE + 1)
        if len(data) > MAX_FILE:
            raise RelayError("安装包中的文件超过检查大小上限。")
        return data
    except OSError as exc:
        raise RelayError("安装包中的文件缺失或无法读取。") from exc


def verify(bundle):
    bundle = local_path(bundle)
    try:
        inventory = json.loads(read_text(bundle / INVENTORY))
    except ValueError as exc:
        raise RelayError("安装包文件清单无效。") from exc
    if (not isinstance(inventory, dict) or set(inventory) != {"schema", "version", "surface", "files"}
            or type(inventory.get("schema")) is not int or inventory["schema"] != 1
            or inventory.get("version") != __version__
            or not isinstance(inventory.get("surface"), str)
            or not isinstance(inventory.get("files"), dict)):
        raise RelayError("不支持此版本或格式的安装包文件清单。")
    expected_fileset = expected_files(inventory["surface"])
    files = inventory["files"]
    if set(files) != expected_fileset:
        raise RelayError("文件清单中有缺失或多余的路径。")
    directories = {parent.as_posix() for name in expected_fileset
                   for parent in Path(name).parents if parent != Path(".")}
    found = set()
    pending = [bundle]
    while pending:
        directory = pending.pop()
        try:
            for path in directory.iterdir():
                name = path.relative_to(bundle).as_posix()
                if linklike(path):
                    raise RelayError("安装包不能包含链接。")
                if path.is_dir() and name in directories:
                    pending.append(path)
                elif path.is_file() and name in expected_fileset | {INVENTORY}:
                    found.add(name)
                else:
                    raise RelayError("安装包中有额外内容，请重新解压到新目录。")
        except OSError as exc:
            raise RelayError("无法列出安装包内容。") from exc
    if found != expected_fileset | {INVENTORY}:
        raise RelayError("安装包缺少文件。")
    for name, expected in files.items():
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise RelayError("安装包中的校验值无效。")
        if hashlib.sha256(file_bytes(bundle / name)).hexdigest() != expected:
            raise RelayError("安装包校验不符，请从可信来源重新安装。")
    return {"version": __version__, "surface": inventory["surface"], "verified_files": len(files)}
