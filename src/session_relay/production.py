"""Versioned project configuration, private-free status and Desktop handoff."""
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlencode
import uuid

from .core import (RelayError, digest, findings, handoff, linklike, load_json, locked,
                   save_json, state_dir)

DEFAULT = {"schema": 3, "step_limit": 95, "desktop_auto_open": False,
           "project_bound": False, "desktop_workspace": None, "desktop_auto_send": False}
DESKTOP_CAPABILITIES = {"workspace_path": True, "prompt_prefill": True,
                        "automatic_send": sys.platform == "win32", "session_settings_clone": False,
                        "automatic_send_requires": "windows-codex-visible-ui-and-project-opt-in",
                        "verified_settings": ["model-and-reasoning", "permissions", "other-composer-controls"]}


def directory(project, create=False):
    path = project / ".session-relay"
    if linklike(path):
        raise RelayError("状态目录不能是链接或重解析点。")
    return state_dir(project) if create else path


def config(project):
    value = load_json(directory(project) / "config.json", dict(DEFAULT))
    if set(value) == {"schema", "step_limit", "desktop_auto_open"} and type(value.get("schema")) is int and value["schema"] == 1:
        value = {**value, "schema": 2, "project_bound": False}
    if (set(value) == {"schema", "step_limit", "desktop_auto_open", "project_bound"}
            and type(value.get("schema")) is int and value["schema"] == 2):
        value = {**value, "schema": 3, "desktop_workspace": None, "desktop_auto_send": False}
    workspace = value.get("desktop_workspace")
    if (set(value) != set(DEFAULT) or type(value.get("schema")) is not int or value.get("schema") != 3
            or type(value.get("step_limit")) is not int
            or not 1 <= value["step_limit"] <= 100000
            or type(value.get("desktop_auto_open")) is not bool
            or type(value.get("project_bound")) is not bool
            or type(value.get("desktop_auto_send")) is not bool
            or (workspace is not None and (not isinstance(workspace, str)
                or len(workspace) > 4096 or any(ord(c) < 32 for c in workspace)
                or not Path(workspace).is_absolute()))):
        raise RelayError("配置格式无效，请检查本地 config.json 文件。")
    return value


def workspace_path(project, workspace):
    from .integrity import local_path
    project = local_path(project)
    workspace = local_path(workspace)
    if not project.is_dir() or not workspace.is_dir() or (workspace != project and workspace not in project.parents):
        raise RelayError("桌面工作区必须存在，并包含指定的项目。")
    return workspace


def public_config(value):
    return {**{k: v for k, v in value.items() if k != "desktop_workspace"},
            "desktop_workspace_configured": value["desktop_workspace"] is not None}


def configure(project, auto_open=None, step_limit=None, desktop_workspace=None, auto_send=None):
    if auto_open is not None and type(auto_open) is not bool:
        raise RelayError("自动打开设置必须为布尔值。")
    if step_limit is not None and (type(step_limit) is not int or not 1 <= step_limit <= 100000):
        raise RelayError("步数阈值必须在 1 到 100000 之间。")
    if auto_send is not None and type(auto_send) is not bool:
        raise RelayError("自动发送设置必须为布尔值。")
    workspace = None if desktop_workspace is None else workspace_path(project, desktop_workspace).as_posix()
    root = directory(project, create=True)
    with locked(root / "config.lock"):
        value = config(project)
        value["project_bound"] = True
        if auto_open is not None:
            value["desktop_auto_open"] = auto_open
        if step_limit is not None:
            value["step_limit"] = step_limit
        if workspace is not None:
            value["desktop_workspace"] = workspace
        if auto_send is not None:
            value["desktop_auto_send"] = auto_send
        if value["desktop_auto_send"] and sys.platform != "win32":
            raise RelayError("自动发送设置目前仅支持 Windows 桌面客户端。")
        save_json(root / "config.json", value)
    return value


def bind_current(project):
    """Bind a host-supplied identity without synthetic hooks or private lookups."""
    from .hooks import bind_session
    from .integrity import local_path
    from .lifecycle import session_hash
    project = local_path(project)
    session = os.environ.get("CODEX_THREAD_ID")
    session_hash(session)
    root = directory(project)
    if not root.is_dir():
        raise RelayError("使用 --bind-current 前请先配置目标项目。")
    with locked(root / "config.lock"):
        settings = config(project)
        if not settings["project_bound"]:
            raise RelayError("使用 --bind-current 前请先配置目标项目。")
        workspace = workspace_path(project, Path(settings["desktop_workspace"])
                                   if settings["desktop_workspace"] is not None else project.parent)
        cwd = local_path(Path.cwd())
        if cwd != workspace and cwd != project and project not in cwd.parents:
            raise RelayError("请在已绑定的工作区或目标项目目录内运行。")
        bind_session(project, workspace, session)
    return {**public_config(settings), "current_session_bound": True}


def resume_current(project, pinned, expected_digest, generation):
    """Claim a pinned cooperative handoff using only the host-supplied identity."""
    from .hooks import bind_session
    from .integrity import local_path
    from . import lifecycle
    project = local_path(project)
    if (not Path(pinned).is_absolute() or local_path(pinned) != project / "HANDOFF.md"
            or not lifecycle.is_hash(expected_digest) or not lifecycle.is_token(generation)
            or digest(handoff(project)) != expected_digest):
        raise RelayError("原提示的项目、交接文件、摘要或代际无效。")
    session = os.environ.get("CODEX_THREAD_ID")
    lifecycle.session_hash(session)
    root = directory(project)
    if not root.is_dir():
        raise RelayError("接续项目尚未配置。")
    with locked(root / "config.lock"):
        settings = config(project)
        if not settings["project_bound"]:
            raise RelayError("接续项目尚未明确绑定。")
        workspace = workspace_path(project, Path(settings["desktop_workspace"])
                                   if settings["desktop_workspace"] else project.parent)
        cwd = local_path(Path.cwd())
        if cwd != workspace and cwd != project and project not in cwd.parents:
            raise RelayError("请在指定工作区或目标项目内接续。")
        if workspace != project and lifecycle.guard(workspace, session):
            raise RelayError(lifecycle.STOP_REASON)
        bind_session(project, workspace, session, generation=generation, expected_digest=expected_digest)
    return {"status": "claimed", "verified_via": "resume-command", "current_session_bound": True,
            "hook_event_recorded": False}


def desktop_registered():
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "codex"):
                return True
        except OSError:
            return False
    return None  # Dispatch itself is authoritative on other platforms.


def desktop_uri(project, thread_id=None, *, handoff_digest=None, generation=None):
    if thread_id is not None:
        try:
            normalized = str(uuid.UUID(thread_id))
        except (ValueError, AttributeError) as exc:
            raise RelayError("桌面会话标识必须使用 UUID 格式。") from exc
        return "codex://threads/" + normalized
    # Never place the handoff body or credentials in an OS URL/event log.
    project = project.resolve(strict=True)
    settings = config(project)
    workspace = workspace_path(project, project.parent if settings["desktop_workspace"] is None else Path(settings["desktop_workspace"]))
    fingerprint = handoff_digest or digest(handoff(project))
    target = json.dumps(project.as_posix(), ensure_ascii=False)
    handoff_path = json.dumps((project / "HANDOFF.md").as_posix(), ensure_ascii=False)
    prompt = ("目标项目=" + target + "；唯一交接=" + handoff_path + "；规范化文本SHA256=" + fingerprint
              + "（UTF-8去BOM，CRLF转LF）。先读本项目规则，核对摘要，再读完整交接和关键文件继续。"
              + "路径按字面值使用/。若workdir报267，先从可用目录用绝对路径访问同一文件，再进入目标项目；"
              + "仅文件确实缺失、路径或摘要不符时停问，禁止搜索其他项目的HANDOFF.md。")
    if generation is not None:
        from .lifecycle import is_token
        if not is_token(generation) or thread_id is not None:
            raise RelayError("接续代际无效。")
        # Public correlation identifier, never the private strict-mode ticket.
        prompt += "；交接代际=" + generation + "；旧会话结束项目工作；目标按技能自动用resume命令领取后继续，无需UserPromptSubmit。"
    query = urlencode({"path": workspace.as_posix(), "prompt": prompt})
    uri = "codex://threads/new?" + query
    if len(uri) > 2048:
        raise RelayError("工作区路径过长，无法生成桌面客户端链接。")
    return uri


def plugin_uri(catalog):
    from .integrity import local_path
    catalog = local_path(catalog)
    if not catalog.is_file() or catalog.name != "marketplace.json":
        raise RelayError("需要本地插件清单 marketplace.json。")
    uri = "codex://plugins/session-relay?" + urlencode({"marketplacePath": str(catalog)})
    if len(uri) > 2048:
        raise RelayError("插件清单路径过长，无法生成桌面客户端链接。")
    return uri


def dispatch(uri):
    if desktop_registered() is False:
        raise RelayError("系统尚未注册桌面客户端链接，请安装受支持的桌面客户端。")
    try:
        if sys.platform == "win32":
            os.startfile(uri)
        else:
            command = ["/usr/bin/open", uri] if sys.platform == "darwin" else ["xdg-open", uri]
            result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=10, check=False)
            if result.returncode:
                raise RelayError("桌面客户端拒绝了打开链接的请求。")
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RelayError("无法打开桌面客户端的官方链接。") from exc


def open_once(project, thread_id=None, opener=None, *, automatic=None, source_session=None):
    text = handoff(project)
    uri = desktop_uri(project, thread_id, handoff_digest=digest(text))
    settings = config(project)
    automatic = settings["desktop_auto_send"] if automatic is None else automatic
    if type(automatic) is not bool:
        raise RelayError("自动发送设置必须为布尔值。")
    if automatic:
        from . import lifecycle, ui
        if (sys.platform != "win32" or thread_id is not None or not settings["project_bound"]
                or not settings["desktop_auto_open"] or not settings["desktop_auto_send"]):
            raise RelayError("自动发送需要 Windows、新会话和项目明确开启 auto-open/auto-send。")
        source = source_session or os.environ.get("CODEX_THREAD_ID")
        transfer = lifecycle.prepare(project, source, expected_digest=digest(text), cooperative=True)
        if transfer["schema"] != 2:
            raise RelayError("已有严格交接状态，不能改为协作发送。")
        uri = desktop_uri(project, handoff_digest=transfer["handoff_digest"], generation=transfer["generation"])
        receipt = {}
        def sender(value):
            receipt.update(ui.automatic_once(project, uri, opener or dispatch))
            if receipt.get("status") != "sent-observed":
                raise RelayError("发送结果不确定，已保留状态且不会自动重试。")
        dispatched = lifecycle.dispatch_once(project, transfer["token"], sender)
        return {**dispatched, **receipt, "handoff_digest": transfer["handoff_digest"],
                "settings_clone_supported": False}
    root = directory(project, create=True)
    key = digest(text + "\n" + uri)
    path = root / ("desktop-" + key + ".json")
    with locked(root / "desktop.lock"):
        if load_json(path, {}):
            return {"status": "already-dispatched-or-uncertain", "handoff_digest": digest(text),
                    "manual_send_required": True, "settings_clone_supported": False}
        record = {"schema": 1, "status": "dispatching", "handoff_digest": digest(text),
                  "manual_send_required": True, "settings_clone_supported": False}
        save_json(path, record)
        try:
            (opener or dispatch)(uri)
            record["status"] = "dispatched"
        except (RelayError, OSError):
            record["status"] = "dispatch-failed-or-uncertain"
            save_json(path, record)
            raise
        save_json(path, record)
        return record


def status(project):
    from .lifecycle import public_status
    root = directory(project)
    result = {"schema": 1, "config": public_config(config(project)),
              "desktop_capabilities": dict(DESKTOP_CAPABILITIES),
              "desktop_handler_registered": desktop_registered(), "handoff_valid": False,
              "sessions": [], "receipts": [], "transfer": public_status(project)}
    try:
        result["handoff_digest"] = digest(handoff(project))
        result["handoff_valid"] = True
    except RelayError:
        pass
    # Explicit bounded diagnostics, no transcript, account, personal path or body.
    if root.exists():
        paths = sorted(root.glob("*.json"))
        if len(paths) > 1000:
            raise RelayError("本地状态文件过多，请手动核对并归档已结束的记录。")
        for path in paths:
            if path.name == "config.json":
                continue
            value = load_json(path, {})
            if path.name.startswith(("receipt-", "desktop-")):
                selected = {k: value[k] for k in ("status", "thread_id", "turn_id", "handoff_digest") if k in value}
                if any(not isinstance(v, str) or len(v) > 256 or findings(v) for v in selected.values()):
                    raise RelayError("回执中的诊断字段无效，请在本地检查记录。")
                result["receipts"].append({k: v for k, v in selected.items() if k in ("status", "handoff_digest")})
            elif len(path.stem) == 64:
                if (type(value.get("steps")) is not int or type(value.get("due")) is not bool
                        or type(value.get("prompted")) is not bool):
                    raise RelayError("会话诊断字段无效。")
                result["sessions"].append({"id_hash": path.stem, "steps": value.get("steps"),
                                            "due": value.get("due"), "prompted": value.get("prompted")})
    return result
