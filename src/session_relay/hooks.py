"""Optional local Codex hooks. No model calls or transcript reads."""
import json
import os
from pathlib import Path
import sys
import re

from .core import RelayError, digest, handoff, load_json, locked, save_json, state_dir
from .production import config, directory, workspace_path
from . import __version__
from . import lifecycle

EVENTS = {"PostModelRequest", "PostToolUse", "Stop", "PreCompact", "UserPromptSubmit",
          "PreToolUse", "SessionStart", "SessionEnd"}
INPUT_WARNING = 180000
TRIGGERS = ("step-limit", "pre-compact", "input-tokens")
NOTICE = ("会话交接提醒。已达到本地交接条件。遵循项目 AGENTS.md，"
          "收尾最小改动，按五节要求更新 HANDOFF.md 并校验，然后停止项目任务。"
          "协作模式发送后旧会话结束项目工作，新会话领取当前代际后继续；"
          "发送与领取结果以本地状态为准。旧严格交接仍遵循自身验证要求。计数是近似值，不是官方限额。")


def execution_denied(event):
    """Emit event-specific supported fields, never invalid common fields."""
    if event == "PreToolUse":
        return {"hookSpecificOutput": {"hookEventName": event, "permissionDecision": "deny",
                                       "permissionDecisionReason": lifecycle.STOP_REASON}}
    if event == "UserPromptSubmit":
        return {"decision": "block", "reason": lifecycle.STOP_REASON}
    if event in {"Stop", "PostToolUse", "SessionStart", "PreCompact"}:
        return lifecycle.denied()
    return {}  # Diagnostic-only events cannot enforce ownership.


def current_digest(project):
    try:
        return digest(handoff(project))
    except RelayError:
        return None


def _binding_target(path):
    from .integrity import local_path
    value = load_json(local_path(path), {})
    if (set(value) != {"schema", "project"} or type(value.get("schema")) is not int
            or value["schema"] != 1 or not isinstance(value.get("project"), str)
            or not Path(value["project"]).is_absolute()):
        raise RelayError("项目绑定无效。")
    return Path(value["project"])


def hook_project(cwd, session=None):
    if not isinstance(cwd, str) or not Path(cwd).is_absolute() or not Path(cwd).is_dir():
        raise RelayError("事件需要有效的工作目录绝对路径。")
    project = Path(cwd).resolve()
    for candidate in (project, *project.parents):
        if isinstance(session, str) and session:
            binding = candidate / ".session-relay" / ("binding-" + digest(session) + ".json")
            if binding.exists():
                target = _binding_target(binding)
                settings = config(target)
                workspace = workspace_path(target, Path(settings["desktop_workspace"])
                                           if settings["desktop_workspace"] is not None else target.parent)
                if (not settings["project_bound"] or workspace != candidate
                        or (project != workspace and project != target and target not in project.parents)):
                    raise RelayError("项目绑定与当前工作区不符。")
                return target
        if ((candidate / ".session-relay/config.json").exists() and config(candidate)["project_bound"]
                or (candidate / ".git").exists()):
            return candidate
    return project


def bind_prompt(payload):
    prompt = payload.get("prompt")
    if not isinstance(prompt, str) or not prompt.startswith("目标项目="):
        return
    decoder = json.JSONDecoder()
    target, end = decoder.raw_decode(prompt[len("目标项目="):])
    remainder = prompt[len("目标项目=") + end:]
    if not remainder.startswith("；唯一交接="):
        raise RelayError("接续提示中的项目格式无效。")
    pinned, end = decoder.raw_decode(remainder[len("；唯一交接="):])
    remainder = remainder[len("；唯一交接=") + end:]
    match = re.match(r"；规范化文本SHA256=([0-9a-f]{64})（", remainder)
    if not isinstance(target, str) or not isinstance(pinned, str) or match is None:
        raise RelayError("接续提示中的项目格式无效。")
    from .integrity import local_path
    project = local_path(Path(target))
    if not Path(target).is_absolute() or local_path(Path(pinned)) != project / "HANDOFF.md":
        raise RelayError("交接文件与指定项目不符。")
    settings = config(project)
    workspace = workspace_path(project, Path(settings["desktop_workspace"])
                               if settings["desktop_workspace"] is not None else project.parent)
    if (not settings["project_bound"] or Path(payload["cwd"]).resolve() != workspace
            or current_digest(project) != match[1]):
        raise RelayError("指定项目未绑定、已过期或不在此工作区内。")
    # A pending transfer cannot be bypassed by an older prefilled URL.
    ticket = re.search(r"；交接凭证=([0-9a-f]{32})(?:；|$)", remainder)
    generation = re.search(r"；交接代际=([0-9a-f]{32})(?:；|$)", remainder)
    bind_session(project, workspace, payload["session_id"], ticket[1] if ticket is not None else None,
                 generation=generation[1] if generation else None, expected_digest=match[1])
    return project


def _resume_path(prompt):
    """Recognize one explicit workspace-relative resume instruction, never search prose."""
    if not isinstance(prompt, str):
        return None
    text = prompt.strip()
    if text.startswith("`阅读 "):
        text, end, tail = text[1:].partition("`")
        if not end or (tail.strip() and not tail.lstrip().startswith(("，", ",", "。", "！", "!"))):
            return None
        if re.search(r"handoff|sha256|摘要|交接凭证|唯一交接|目标项目|继续执行", tail, re.I):
            return None
    match = re.fullmatch(r"阅读 ([^\r\n]{1,1024})/HANDOFF[.]md 继续执行[。！!]?", text)
    if not match:
        return None
    parts = match[1].split("/")
    if any(not re.fullmatch(r"[\w. &()-]{1,255}", part) or part != part.strip() or part.endswith(".")
           for part in parts):
        return None
    return Path(*parts)


def _bind_resume(payload, routed, relative):
    """Bind an already opted-in project. A short prompt can never claim a transfer."""
    from .integrity import local_path
    workspace = local_path(Path(payload["cwd"]))
    project = local_path(workspace / relative)
    settings = config(project)
    if not settings["project_bound"]:
        return None
    expected = workspace_path(project, Path(settings["desktop_workspace"])
                              if settings["desktop_workspace"] else project.parent)
    session = payload["session_id"]
    if workspace != expected:
        return {"decision": "block", "reason": "指定项目与当前工作区不匹配。请核对项目的工作区设置。"}
    for root in dict.fromkeys((routed, workspace, project)):
        if lifecycle.guard(root, session):
            return execution_denied("UserPromptSubmit")
    fingerprint = current_digest(project)
    if fingerprint is None:
        return {"decision": "block", "reason": "指定项目的 HANDOFF.md 缺失或校验失败。请检查五节内容。"}
    bind_session(project, workspace, session)
    _observe(project, session, "UserPromptSubmit")
    if lifecycle.guard(project, session):
        return execution_denied("UserPromptSubmit")
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext":
            "已绑定指定项目。继续前校验 HANDOFF.md 的规范化文本 SHA256 为 " + fingerprint}}


def bind_session(project, workspace, session, token=None, *, generation=None, expected_digest=None):
    """Shared binding transaction; credentials are supplied only by pinned prompts."""
    key = lifecycle.session_hash(session)
    root = state_dir(workspace)
    path = root / ("binding-" + key + ".json")
    value = {"schema": 1, "project": project.as_posix()}
    with locked(root / "bindings.lock"):
        previous = load_json(path, value)
        if previous != value or type(previous.get("schema")) is not int:
            raise RelayError("当前会话已绑定其他项目。")
        if token is not None or generation is not None:
            lifecycle.claim(project, session, token, generation=generation, expected_digest=expected_digest,
                            persist_binding=lambda: save_json(path, value))
            return
        if lifecycle.guard(project, session):
            raise RelayError("目标会话需要有效的交接凭证才能继续。")
        save_json(path, value)


def _observation_file(root, session):
    # Keep versioned evidence separate from counters read by earlier clients.
    return root / ("observed-" + __version__ + "-" + lifecycle.session_hash(session) + ".json")


def _observation(path):
    value = load_json(path, {"events": [], "trigger": None})
    events = value.get("events")
    if (set(value) != {"events", "trigger"} or not isinstance(events, list)
            or len(events) > len(EVENTS) or any(not isinstance(e, str) or e not in EVENTS for e in events)
            or value["trigger"] not in (None, *TRIGGERS)):
        raise RelayError("事件观察记录无效。")
    return value


def _observe(project, session, event, trigger=None):
    # Diagnostics must never change an ownership decision or delay SessionEnd.
    try:
        root = directory(project)
        if not root.is_dir():
            return
        path = _observation_file(root, session)
        if trigger is None and event in _observation(path)["events"]:
            return
        with locked(root / "observations.lock", timeout=0.1):
            value = _observation(path)
            value["events"] = sorted(set(value["events"]) | {event})
            if trigger:
                value["trigger"] = trigger
            save_json(path, value)
    except (RelayError, OSError, RecursionError):
        print("会话交接暂时无法记录本地事件。", file=sys.stderr)


def _load_counter(path, *, diagnostic=False):
    state = load_json(path, {"schema": 1, "steps": 0, "seen": [], "due": False, "prompted": False})
    if diagnostic:  # Older status snapshots may lack the deduplication window.
        state.setdefault("seen", [])
    if (set(state) - {"schema", "steps", "seen", "due", "prompted", "due_digest", "desktop_status", "notice_sent"}
            or type(state.get("schema", 1)) is not int or state.get("schema", 1) != 1
            or type(state.get("steps")) is not int or not 0 <= state["steps"] <= 1000000000
            or not isinstance(state.get("seen"), list) or len(state["seen"]) > min(512, state["steps"])
            or any(not lifecycle.is_hash(x) for x in state["seen"])
            or state.get("due_digest") is not None and not lifecycle.is_hash(state["due_digest"])
            or ("desktop_status" in state and state["desktop_status"] not in
                ("dispatched", "already-dispatched-or-uncertain", "manual-open-required",
                 "sent-observed", "already-sent-or-uncertain", "waiting-source-end", "lifecycle-blocked", "ready"))
            or type(state.get("notice_sent", False)) is not bool
            or type(state.get("due")) is not bool or type(state.get("prompted")) is not bool):
        raise RelayError("事件状态记录格式无效。")
    state["schema"] = 1  # Backward-compatible adoption of the v0.1 state.
    return state


def _workspace_counter(project, key, settings):
    """Only read the same identity's pre-binding history. Never acquire a second counter lock."""
    if not settings["project_bound"]:
        return {}
    try:
        workspace = workspace_path(project, Path(settings["desktop_workspace"])
                                   if settings["desktop_workspace"] else project.parent)
        if workspace == project:
            return {}
        root = directory(workspace)
        binding = root / ("binding-" + key + ".json")
        if not binding.exists() or _binding_target(binding) != project:
            return {}
        return _load_counter(root / (key + ".json"))
    except (RelayError, OSError, ValueError, RecursionError):
        # Parent history is supplementary. Keep local counting and Stop functional.
        return None


def _step_counts(state, workspace):
    local = state.get("steps", 0)
    if workspace is None:
        return {"effective_steps": local, "workspace_contribution": None}
    shared = set(state.get("seen", ())).intersection(workspace.get("seen", ()))
    extra = workspace.get("steps", 0) - len(shared)
    return {"effective_steps": local + extra, "workspace_contribution": extra}


def current_status(project):
    """Read only the host-supplied identity, without acquiring or creating locks."""
    session = os.environ.get("CODEX_THREAD_ID")
    result = {"version": __version__, "host_identity_present": bool(session),
              "workspace_routes_to_project": None, "counter": None, "observed_events": [],
              "trigger": None, "input_warning": INPUT_WARNING,
              "effective_steps": None, "workspace_contribution": None}
    settings = config(project)
    if not session:
        return result
    workspace = workspace_path(project, Path(settings["desktop_workspace"])
                               if settings["desktop_workspace"] else project.parent)
    result["workspace_routes_to_project"] = hook_project(str(workspace), session) == project
    root = directory(project)
    key = lifecycle.session_hash(session)
    path = root / (key + ".json")
    state = {}
    if path.exists():
        state = _load_counter(path, diagnostic=True)
        result["counter"] = {k: state[k] for k in ("steps", "due", "prompted")}
    result.update(_step_counts(state, _workspace_counter(project, key, settings)))
    record = _observation(_observation_file(root, session))
    result.update(observed_events=record["events"], trigger=record["trigger"])
    return result


def _trigger(payload, steps, limit, completed):
    if payload["hook_event_name"] == "PreCompact":
        return "pre-compact"
    if completed and payload["hook_event_name"] == "PostModelRequest":
        usage = payload.get("token_usage")
        count = usage.get("input_tokens") if isinstance(usage, dict) else None
        if type(count) is int and count >= INPUT_WARNING:
            return "input-tokens"
    return "step-limit" if steps >= limit else None


def handle(payload, limit=None):
    event = payload.get("hook_event_name")
    if event not in EVENTS:
        return {}
    session = payload.get("session_id")
    cwd = payload.get("cwd")
    if not isinstance(session, str) or not session or len(session) > 4096:
        raise RelayError("事件缺少有效的会话标识。")
    project = hook_project(cwd, session)
    settings = config(project)
    if limit is None:
        limit = settings["step_limit"]
    if event == "SessionStart" and payload.get("source") not in ("resume", "compact"):
        return {}
    if event == "SessionEnd":
        if (project / ".session-relay").exists():
            lifecycle.observe_end(project, session)
            _observe(project, session, event)
        return {}
    if event == "UserPromptSubmit":
        if lifecycle.retired(project, session):
            return execution_denied(event)
        bound = bind_prompt(payload)
        if bound is None:
            relative = _resume_path(payload.get("prompt"))
            if relative is not None:
                resume = _bind_resume(payload, project, relative)
                if resume is not None:
                    return resume
        _observe(bound or project, session, event)
        return execution_denied(event) if lifecycle.guard(bound or project, session) else {}
    fence = lifecycle.guard(project, session)
    if fence or event == "PreToolUse":
        _observe(project, session, event)
        return execution_denied(event) if fence else {}
    if event == "SessionStart":
        _observe(project, session, event)
        if (payload["source"] != "compact"
                or not (directory(project) / (digest(session) + ".json")).exists()):
            return {}
    if type(limit) is not int or not 1 <= limit <= 100000:
        raise RelayError("步数阈值必须在 1 到 100000 之间。")
    if "stop_hook_active" in payload and type(payload["stop_hook_active"]) is not bool:
        raise RelayError("stop_hook_active 必须为布尔值。")
    root = state_dir(project)
    key = digest(session)
    send_pending = False
    with locked(root / (key + ".lock")):
        path = root / (key + ".json")
        state = _load_counter(path)
        workspace = _workspace_counter(project, key, settings)
        # Only explicit stable event identifiers can be deduplicated. Missing IDs
        # count each delivery, so retries may overcount conservatively.
        identifier = payload.get("request_id") if event == "PostModelRequest" else payload.get("tool_use_id")
        event_key = digest(event + ":" + str(identifier)) if identifier is not None else None
        duplicate = event_key is not None and (event_key in state["seen"]
                                               or event_key in (workspace or {}).get("seen", ()))
        was_due = bool(state.get("due"))
        completed = not duplicate and (event == "PostToolUse" or
            event == "PostModelRequest" and payload.get("status", "completed") == "completed")
        if completed:
            state["steps"] = min(state["steps"] + 1, 1000000000)
            if event_key:
                state["seen"] = (state["seen"] + [event_key])[-512:]
        steps = _step_counts(state, workspace)["effective_steps"]
        trigger = None if was_due or event == "SessionStart" else _trigger(payload, steps, limit, completed)
        if trigger:
            state["due"] = True
            state["due_digest"] = current_digest(project)
        result = {}
        # SessionStart(compact) can notify the immediate continuation before its first tool.
        if state["due"] and not state.get("notice_sent") and event in {"PostToolUse", "SessionStart"}:
            result = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": NOTICE}}
            state["notice_sent"] = True
        if event == "Stop" and state["due"] and not state.get("prompted"):
            fresh = current_digest(project)
            if not payload.get("stop_hook_active") and (fresh is None or fresh == state.get("due_digest")):
                state["prompted"] = True
                result = {"decision": "block", "reason": NOTICE}
        if event == "Stop" and state["due"]:
            fresh = current_digest(project)
            settings = config(project)
            project_known = settings["project_bound"]
            if fresh and fresh != state.get("due_digest") and settings["desktop_auto_open"] and project_known:
                try:
                    send_pending = settings["desktop_auto_send"]
                    transfer = lifecycle.prepare(project, session, expected_digest=fresh, cooperative=send_pending)
                    state["desktop_status"] = transfer["phase"]
                    result = {"continue": False, "stopReason":
                        "进度已保存。旧会话结束项目工作。发送和接管结果以本地状态为准。"}
                except (RelayError, OSError):
                    send_pending = False
                    state["desktop_status"] = "lifecycle-blocked"
                    result = execution_denied(event)
        save_json(path, state)
        _observe(project, session, event, trigger)
    # A target may claim and even prepare its successor during UI send. Never
    # hold a source counter lock across desktop dispatch or target binding.
    if send_pending:
        from .production import open_once
        try:
            open_once(project, automatic=True, source_session=session)
        except (RelayError, OSError):
            return {"continue": False, "stopReason":
                    "交接已封存，自动发送失败或结果不确定。请检查本地状态与桌面草稿，勿自动重发。"}
    return result


def run():
    # Diagnostic events fail open; known execution gates deny on local errors.
    # Emit only a fixed diagnostic, never the payload, transcript or exception.
    payload = None
    try:
        raw = sys.stdin.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise RelayError("事件输入过大。")
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise RelayError("事件输入必须是对象。")
        override = os.environ.get("SESSION_RELAY_STEP_LIMIT")
        result = handle(payload, int(override) if override is not None else None)
    except (RelayError, OSError, ValueError, TypeError, KeyError, RecursionError):
        print("会话交接暂时无法处理事件，请先检查本地状态。", file=sys.stderr)
        # An invalid unrelated event must not create a Stop continuation loop.
        # Known execution gates must not turn a failed ownership check into allow.
        event = payload.get("hook_event_name") if isinstance(payload, dict) else None
        result = (execution_denied(event) if isinstance(event, str) and event
                  in {"PreToolUse", "UserPromptSubmit", "Stop", "SessionStart", "PreCompact"} else {})
    print(json.dumps(result, ensure_ascii=False))
    return 0
