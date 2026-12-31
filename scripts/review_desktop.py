"""只读核对已注册的开发版本、本地缓存和当前会话的事件记录。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from session_relay import __author__, __version__, core, hooks, installer, integrity, production

VERSION = re.compile(r"[0-9]{1,8}\.[0-9]{1,8}\.[0-9]{1,8}")
LOCAL_BUNDLE = re.compile(r"[.]/[.]session-relay/plugins/session-relay-(" + VERSION.pattern
                          + r")-(codex-local|portable)(?:-([0-9a-f]{12}))?")
DEVELOPMENT = (".git", ".github", ".session-relay", "AGENTS.md", "DEVELOPMENT.md",
               "HANDOFF.md", "build", "dist", "tests")


def registered_bundle(workspace):
    catalog = core.load_json(integrity.local_path(workspace / ".agents/plugins/marketplace.json"), {})
    entries = catalog.get("plugins")
    if (not isinstance(catalog.get("name"), str) or not catalog["name"].strip()
            or not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries)):
        raise core.RelayError("工作区插件清单缺失或无效。")
    sources = [entry.get("source") for entry in entries if entry.get("name") == "session-relay"]
    source = sources[0] if len(sources) == 1 and isinstance(sources[0], dict) else {}
    relative = source.get("path")
    match = LOCAL_BUNDLE.fullmatch(relative) if isinstance(relative, str) else None
    if (not match or match.group(1, 2) != (__version__, "codex-local")
            or source != installer.catalog_entry(relative)["source"]):
        raise core.RelayError("请确认工作区只注册了一份本地候选版。")
    bundle = integrity.local_path(workspace / relative)
    if integrity.verify(bundle)["surface"] != "codex-local":
        raise core.RelayError("已注册的候选版缺少本地事件命令。")
    # A parallel build of the same version must identify its exact inventory.
    if match[3] and hashlib.sha256(integrity.file_bytes(bundle / integrity.INVENTORY)).hexdigest()[:12] != match[3]:
        raise core.RelayError("候选目录与文件清单摘要不符。")
    return bundle, catalog.get("name")


def developer_matches(manifest, *keys):
    value = manifest
    for key in keys:
        if not isinstance(value, dict):
            return False
        value = value.get(key)
    return value == __author__


def version(data):
    value = data.get("version")
    return value if isinstance(value, str) and VERSION.fullmatch(value) else None


def manifests(root):
    return [core.load_json(integrity.local_path(root / name), {})
            for name in ("plugin.json", ".codex-plugin/plugin.json")]


def bundle_metadata(root):
    standard, native = manifests(root)
    inventory = core.load_json(integrity.local_path(root / integrity.INVENTORY), {})
    developer_ok = (developer_matches(standard, "author", "name")
                    and developer_matches(standard, "extensions", "com.openai", "interface", "developerName")
                    and developer_matches(native, "interface", "developerName"))
    events = core.load_json(integrity.local_path(root / "hooks/hooks.json"), {}).get("hooks", {})
    return {"manifest_versions": [version(standard), version(native)], "inventory_version": version(inventory),
            "developer_matches": developer_ok, "manifests_match_source": [standard, native] == manifests(ROOT),
            "registered_events": sorted(hooks.EVENTS.intersection(events)) if isinstance(events, dict) else [],
            "development_entries": [name for name in DEVELOPMENT if (root / name).exists()]}


def runtime_matches_source(root):
    """Compare verified plugin code to this checkout, independent of manifest version."""
    files = ["hooks/hooks.json", "scripts/relay.py"]
    files.extend(sorted(name for name in integrity.BASE_FILES
                        if name.startswith("src/session_relay/") and name.endswith(".py")))
    hashes = core.load_json(root / integrity.INVENTORY, {}).get("files")
    if not isinstance(hashes, dict):
        raise core.RelayError("无法读取候选文件清单。")
    for name in files:
        data = integrity.file_bytes(integrity.local_path(ROOT / name)).replace(b"\r\n", b"\n")
        if hashlib.sha256(data).hexdigest() != hashes.get(name):
            return False
    return True


def compare_cache(root, inventory):
    result = {"directory": root.name, "matches_deployment": False, "runtime_matches_source": None}
    try:
        result.update(bundle_metadata(integrity.local_path(root)))
        integrity.verify(root)
        result["runtime_matches_source"] = runtime_matches_source(root)
        result["matches_deployment"] = integrity.file_bytes(root / integrity.INVENTORY) == inventory
    except (core.RelayError, OSError, RecursionError):
        result["candidate_inventory_valid"] = False
    else:
        result["candidate_inventory_valid"] = True
    return result


def other_marketplace(root, market):
    """Compare explicit project roots without executing or following arbitrary sources."""
    path = integrity.local_path(root / ".agents/plugins/marketplace.json")
    if not root.is_dir():
        return {"status": "missing-root"}
    if not path.exists():
        return {"status": "no-catalog"}
    catalog = core.load_json(path, {})
    name, entries = catalog.get("name"), catalog.get("plugins")
    if (not isinstance(name, str) or not name.strip() or not isinstance(entries, list)
            or not all(isinstance(e, dict) and isinstance(e.get("name"), str) for e in entries)):
        return {"status": "invalid-catalog"}
    if name != market:
        return {"status": "different-market"}
    sources = [e.get("source") for e in entries if e["name"] == "session-relay"]
    if not sources:
        return {"status": "same-market"}
    result = {"status": "same-plugin", "entries": len(sources), "manifest_versions": None}
    if len(sources) != 1 or not isinstance(sources[0], dict) or sources[0].get("source") != "local":
        return result
    relative = sources[0].get("path")
    if not isinstance(relative, str) or not (relative == "./" or LOCAL_BUNDLE.fullmatch(relative)):
        return result
    try:
        result["manifest_versions"] = [version(data) for data in manifests(root / relative)]
    except (core.RelayError, OSError, ValueError, RecursionError):
        pass  # Even a broken source still advertises the same identity.
    return result


def review_marketplace(workspace, cache_root, other_roots=()):
    workspace = integrity.local_path(workspace)
    cache_root = integrity.local_path(cache_root)
    bundle, market = registered_bundle(workspace)
    deployed = bundle_metadata(bundle)
    deployed["runtime_matches_source"] = runtime_matches_source(bundle)
    if (deployed["manifest_versions"] != [__version__] * 2 or not deployed["developer_matches"]
            or deployed["registered_events"] != sorted(hooks.EVENTS)):
        raise core.RelayError("候选版清单的版本、开发者或事件名称与预期不符。")
    inventory = integrity.file_bytes(bundle / integrity.INVENTORY)
    candidates = sorted(cache_root.iterdir()) if cache_root.exists() else []
    caches = [compare_cache(path, inventory) for path in candidates
              if path.name == "local" or VERSION.fullmatch(path.name)]
    others = []
    seen = {workspace}
    for supplied in other_roots:
        try:
            root = integrity.local_path(supplied)
            if root in seen:
                continue
            seen.add(root)
            others.append(other_marketplace(root, market))
        except (core.RelayError, OSError, ValueError, RecursionError):
            others.append({"status": "unreadable"})
    return {"deployment": deployed, "caches": caches, "other_marketplaces": others,
            "marketplace_at_git_root": (workspace / ".git").exists(),
            "cache_path_matches_plugin": cache_root.parent.name == market and cache_root.name == "session-relay",
            "matching_cache_found": any(item["matches_deployment"] for item in caches)}


def counter_write_order(counter, cache):
    """Compare local writes only. Neither timestamp establishes event delivery."""
    try:
        counter_time = integrity.local_path(counter).stat().st_mtime_ns
        cache_time = integrity.local_path(cache).stat().st_mtime_ns
    except (OSError, core.RelayError):
        return "unknown"
    if counter_time == cache_time:
        return "same-time"
    return "before" if counter_time < cache_time else "after"


def review(project, cache_root, other_roots=()):
    project = integrity.local_path(project)
    settings = production.config(project)
    if not settings["project_bound"]:
        raise core.RelayError("请先配置项目。")
    workspace = production.workspace_path(project, Path(settings["desktop_workspace"])
                                          if settings["desktop_workspace"] else project.parent)
    result = review_marketplace(workspace, cache_root, other_roots)
    current = hooks.current_status(project)
    result["project"] = current
    for cache in result["caches"]:
        order = "unknown"
        if cache["matches_deployment"] and result["cache_path_matches_plugin"] and current["counter"] is not None:
            key = core.digest(os.environ["CODEX_THREAD_ID"])
            order = counter_write_order(production.directory(project) / (key + ".json"),
                                        cache_root / cache["directory"])
        cache["project_counter_write_vs_cache_dir"] = order
    if workspace != project and current["host_identity_present"]:
        session = os.environ["CODEX_THREAD_ID"]
        root = production.directory(workspace)
        try:
            steps = core.load_json(root / (core.digest(session) + ".json"), {}).get("steps")
        except (core.RelayError, OSError, RecursionError):
            steps = None
        try:
            events = hooks._observation(hooks._observation_file(root, session))["events"]
        except (core.RelayError, OSError, RecursionError):
            events = None
        result["workspace"] = {"steps": steps if type(steps) is int and 0 <= steps <= 1000000000 else None,
                               "observed_events": events}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--project", type=Path, default=Path.cwd())
    source.add_argument("--marketplace-root", type=Path, help="仅核对本地市场与缓存，无需配置项目")
    parser.add_argument("--cache-root", type=Path, required=True, help="会话交接缓存的上级目录，其中应有版本号目录或 local 目录")
    parser.add_argument("--also-check-root", type=Path, action="append", default=[],
                        help="额外核对一个已知的本地市场根目录，可重复指定，不扫描其他项目")
    arguments = parser.parse_args()
    try:
        report = (review_marketplace(arguments.marketplace_root, arguments.cache_root, arguments.also_check_root)
                  if arguments.marketplace_root else review(arguments.project, arguments.cache_root, arguments.also_check_root))
        print(json.dumps(report, sort_keys=True))
    except (core.RelayError, OSError, ValueError, RecursionError):
        sys.exit("无法完成核验。请检查市场清单、候选版本和插件缓存目录。")
