"""Optional local Codex hooks. No model calls or transcript reads."""
import json
import os
from pathlib import Path
import sys

from .core import RelayError, digest, handoff, load_json, locked, save_json, state_dir

EVENTS = {"PostModelRequest", "PostToolUse", "Stop", "PreCompact"}
NOTICE = ("Session Relay: 已达到本地交接触发条件。遵循项目 AGENTS.md，"
          "收尾最小改动，按五节要求更新 HANDOFF.md 并校验，然后停止工作并提示新会话接续。"
          "不要调用模型或自动新建线程。计数仅为可观察事件近似值，不是官方限额。")


def current_digest(project):
    try:
        return digest(handoff(project))
    except RelayError:
        return None


def handle(payload, limit=95):
    event = payload.get("hook_event_name")
    if event not in EVENTS:
        return {}
    session = payload.get("session_id")
    cwd = payload.get("cwd")
    if not isinstance(session, str) or not session or len(session) > 4096:
        raise RelayError("Hook requires a bounded session_id.")
    if not isinstance(cwd, str) or not Path(cwd).is_absolute() or not Path(cwd).is_dir():
        raise RelayError("Hook requires an existing absolute cwd.")
    if not isinstance(limit, int) or not 1 <= limit <= 100000:
        raise RelayError("Step threshold must be between 1 and 100000.")
    project = Path(cwd).resolve()
    directory = state_dir(project)
    key = digest(session)
    with locked(directory / (key + ".lock")):
        path = directory / (key + ".json")
        state = load_json(path, {"steps": 0, "seen": [], "due": False, "prompted": False})
        if not isinstance(state.get("steps"), int) or not isinstance(state.get("seen"), list):
            raise RelayError("Hook state schema is invalid.")
        # Only explicit stable event identifiers can be deduplicated. Missing IDs
        # count each delivery, so retries may overcount conservatively.
        identifier = payload.get("request_id") if event == "PostModelRequest" else payload.get("tool_use_id")
        event_key = digest(event + ":" + str(identifier)) if identifier is not None else None
        duplicate = event_key is not None and event_key in state["seen"]
        was_due = bool(state.get("due"))
        if event in {"PostModelRequest", "PostToolUse"} and not duplicate:
            state["steps"] += 1
            if event_key:
                state["seen"] = (state["seen"] + [event_key])[-512:]
        if not was_due and (state["steps"] >= limit or event == "PreCompact"):
            state["due"] = True
            state["due_digest"] = current_digest(project)
        result = {}
        if state["due"] and not was_due and event != "Stop":
            result = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": NOTICE}}
        if event == "Stop" and state["due"] and not state.get("prompted"):
            fresh = current_digest(project)
            if not payload.get("stop_hook_active") and (fresh is None or fresh == state.get("due_digest")):
                state["prompted"] = True
                result = {"decision": "block", "reason": NOTICE}
        save_json(path, state)
        return result


def run():
    # Hook failures fail open to avoid trapping the host in a continuation loop.
    # Emit only a fixed diagnostic, never the payload, transcript or exception.
    try:
        raw = sys.stdin.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise RelayError("Hook input too large.")
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise RelayError("Hook input must be an object.")
        limit = int(os.environ.get("SESSION_RELAY_STEP_LIMIT", "95"))
        result = handle(payload, limit)
    except (RelayError, OSError, ValueError, TypeError, KeyError):
        print("Session Relay hook unavailable; use the skill/manual handoff workflow.", file=sys.stderr)
        result = {}
    print(json.dumps(result, ensure_ascii=False))
    return 0
