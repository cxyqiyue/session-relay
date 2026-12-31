"""Offline deployment and documented local marketplace registration."""
import json
import os
from pathlib import Path
import re
import tempfile

from . import __version__
from .core import RelayError, atomic_write, digest, locked, read_text, state_dir
from .integrity import INVENTORY, expected_files, file_bytes, local_path, verify
from .production import config

MARKETPLACE_NAME = "session-relay-local"


def catalog_entry(path):
    return {"name": "session-relay", "source": {"source": "local", "path": path},
            "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
            "category": "Productivity"}


def install(bundle, destination):
    bundle, destination = local_path(bundle), local_path(destination)
    result = verify(bundle)
    if destination == bundle or bundle in destination.parents or destination in bundle.parents:
        raise RelayError("安装目录与源目录不能相同或互相包含。")
    if destination.exists():
        raise RelayError("目标目录已存在，请选择新的版本目录。")
    if not destination.parent.is_dir():
        raise RelayError("目标目录的上级目录必须存在。")
    # Stage on the same volume; never merge or edit client configuration.
    with tempfile.TemporaryDirectory(prefix=".relay-install-", dir=destination.parent) as temporary:
        staged = Path(temporary) / "bundle"
        staged.mkdir()
        for name in sorted(expected_files(result["surface"]) | {INVENTORY}):
            target = staged / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(file_bytes(bundle / name))
        verify(staged)
        local_path(destination)
        if destination.exists():
            raise RelayError("安装期间目标目录已被创建，未替换任何文件。")
        os.rename(staged, destination)
    return {**result, "status": "files-installed-client-activation-required"}


def setup(bundle, workspace, replace_entry=False):
    """Register a relative local source; never enable or trust it for the user."""
    bundle, workspace = local_path(bundle), local_path(workspace)
    result = verify(bundle)
    if not workspace.is_dir():
        raise RelayError("工作区目录必须存在。")
    root = local_path(workspace / ".session-relay")
    catalog_path = local_path(workspace / ".agents/plugins/marketplace.json")
    relative = ".session-relay/plugins/session-relay-" + __version__ + "-" + result["surface"]
    destination = local_path(workspace / relative)
    desired = catalog_entry("./" + relative)
    root = state_dir(workspace)
    with locked(root / "setup.lock"):
        config(workspace)  # Refuse invalid existing project settings before editing a catalog.
        original = read_text(catalog_path) if catalog_path.exists() else None
        try:
            catalog = json.loads(original) if original is not None else {"name": MARKETPLACE_NAME, "plugins": []}
        except ValueError as exc:
            raise RelayError("本地插件清单无效，未修改清单。") from exc
        if (not isinstance(catalog, dict) or not isinstance(catalog.get("name"), str)
                or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", catalog["name"])
                or not isinstance(catalog.get("plugins"), list) or len(catalog["plugins"]) > 100
                or any(not isinstance(p, dict) or not isinstance(p.get("name"), str) for p in catalog["plugins"])):
            raise RelayError("不支持现有插件清单的格式，未修改清单。")
        names = [p["name"] for p in catalog["plugins"]]
        if len(names) != len(set(names)):
            raise RelayError("本地插件清单中存在同名插件。")
        entry = next((p for p in catalog["plugins"] if p["name"] == "session-relay"), None)
        if entry is not None and entry.get("source") != desired["source"] and not replace_entry:
            raise RelayError("已有其他会话交接来源。请先核对，再使用 --replace-entry。")
        updated = json.loads(json.dumps(catalog))
        if entry is None:
            updated["plugins"].append(desired)
        else:
            current = updated["plugins"][names.index("session-relay")]
            policy = current.setdefault("policy", {})
            if not isinstance(policy, dict):
                raise RelayError("现有插件策略无效，未修改清单。")
            for field, default in desired["policy"].items():
                policy.setdefault(field, default)
            current.setdefault("category", desired["category"])
            current["source"] = desired["source"]
        if original is not None and updated != catalog:
            backups = local_path(root / "backups")
            backups.mkdir(mode=0o700, exist_ok=True)
            backup = backups / ("marketplace-" + digest(original) + ".json")
            if backup.exists():
                if read_text(backup) != original:
                    raise RelayError("已有插件清单备份与原文件不符，请检查本地备份。")
            else:
                atomic_write(backup, original)
        destination.parent.mkdir(mode=0o700, exist_ok=True)
        if destination.exists():
            verify(destination)
            if file_bytes(destination / INVENTORY) != file_bytes(bundle / INVENTORY):
                raise RelayError("已安装的同版本文件与此包不符，请使用经审阅的新版本。")
        else:
            install(bundle, destination)
        if original is None or updated != catalog:
            local_path(catalog_path)
            catalog_path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(catalog_path, json.dumps(updated, indent=2, ensure_ascii=False) + "\n")
    return {**result, "status": "local-marketplace-ready-client-install-and-trust-required",
            "plugin": "session-relay@" + catalog["name"]}
