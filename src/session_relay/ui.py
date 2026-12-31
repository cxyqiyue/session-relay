"""Explicitly opted-in Windows UI handoff; no upstream or transcript access."""
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import parse_qs, urlparse

from .core import RelayError, digest, handoff, load_json, locked, save_json, state_dir

LABELS = {"composer": ["和 Codex 一起工作", "Work with Codex", "Message Codex"],
          "permissions": ["更改权限", "Change permissions"],
          "send": ["发送", "发送消息", "Send", "Send message"],
          "submit": ["发送", "发送消息", "Send", "Send message", "停止", "Stop",
                     "引导", "Steer", "Queue", "排队"],
          "attach": ["添加文件等内容", "Add files and more"]}
SEND_OBSERVATIONS = frozenset({
    "COMPOSER_NOT_CLEARED", "COMPOSER_UNAVAILABLE_OR_AMBIGUOUS",
    "COMPOSER_ID_CHANGED_OR_UNREADABLE", "COMPOSER_LABEL_CHANGED", "COMPOSER_HIDDEN_OR_UNAVAILABLE",
    "SESSION_SETTINGS_MISMATCH", "DESKTOP_PROCESS_CHANGED", "AMBIGUOUS_DESKTOP_WINDOW",
    "DESKTOP_WINDOW_CHANGED_OR_UNREADABLE", "PINNED_MESSAGE_NOT_CONFIRMED",
    "PERMISSIONS_UNREADABLE", "MODEL_UNREADABLE_OR_AMBIGUOUS", "UI_OBSERVATION_UNAVAILABLE",
    "UI_BRIDGE_TIMEOUT", "UI_BRIDGE_OUTPUT_INVALID", "UI_BRIDGE_UNAVAILABLE",
})
SEND_CONFIRMATIONS = frozenset({"original-composer-cleared", "rendered-pinned-prompt"})


def send_observation(value):
    return value if isinstance(value, str) and value in SEND_OBSERVATIONS else "UI_OBSERVATION_UNAVAILABLE"


class BridgeError(RelayError):
    def __init__(self, code):
        self.code = send_observation(code)
        super().__init__("本地界面操作未确认（" + self.code + "）。已保留状态，请勿自动重试。")


def settings(value):
    if (not isinstance(value, dict) or set(value) != {"model", "permissions", "other_controls"}
            or any(not isinstance(v, list) or len(v) > 16
                   or any(not isinstance(s, str) or not 1 <= len(s) <= 256 or any(ord(c) < 32 for c in s)
                          for s in v) for v in value.values())
            or not value["model"] or not value["permissions"]):
        raise RelayError("无法确认界面设置，未发送消息。")
    return value


def bridge(action, **fields):
    if sys.platform != "win32":
        raise RelayError("自动界面交接仅支持 Windows Codex Desktop。")
    executable = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    core = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "PowerShell/7/pwsh.exe"
    if core.is_file():
        executable = core
    command = [str(executable), "-NoProfile", "-NonInteractive", "-File", str(Path(__file__).with_name("windows_ui.ps1"))]
    request = json.dumps({"action": action, "labels": LABELS, **fields}, ensure_ascii=True)
    try:
        result = subprocess.run(command, input=request.encode("ascii"), capture_output=True,
                                timeout=25, creationflags=0x08000000, check=False)
        if len(result.stdout) > 32768:
            raise ValueError
        value = json.loads(result.stdout.decode("utf-8-sig"))
    except subprocess.TimeoutExpired as exc:
        raise BridgeError("UI_BRIDGE_TIMEOUT") from exc
    except OSError as exc:
        raise BridgeError("UI_BRIDGE_UNAVAILABLE") from exc
    except ValueError as exc:
        raise BridgeError("UI_BRIDGE_OUTPUT_INVALID") from exc
    if (not isinstance(value, dict) or type(value.get("schema")) is not int or value.get("schema") != 1
            or result.returncode or value.get("status") not in {"inspected", "sent-observed", "send-invoked-unconfirmed"}):
        code = value.get("error") if isinstance(value, dict) else None
        if not isinstance(code, str) or not code.isascii() or not code.replace("_", "").isalpha() or len(code) > 80:
            code = "UI_OPERATION_UNAVAILABLE_OR_UNCERTAIN"
        raise RelayError("桌面界面已阻止操作，错误代码为 " + code + "。不会自动重试。")
    settings(value.get("settings"))
    if type(value.get("process_id")) is not int or value["process_id"] <= 0:
        raise RelayError("无法确认桌面客户端中的会话身份。")
    if value["status"] == "send-invoked-unconfirmed":
        value["send_observation"] = send_observation(value.get("send_observation"))
    if value["status"] == "sent-observed" and (not isinstance(value.get("send_confirmation"), str)
                                               or value["send_confirmation"] not in SEND_CONFIRMATIONS):
        raise RelayError("发送确认类别无效，已保留状态且不会自动重试。")
    return value


def automatic_once(project, uri, opener, actor=None):
    """Capture source, open one pinned draft, verify settings, invoke Send once."""
    actor = actor or bridge
    text = handoff(project)
    fingerprint = digest(text)
    parsed = urlparse(uri)
    query = parse_qs(parsed.query)
    if ((parsed.scheme, parsed.netloc, parsed.path) != ("codex", "threads", "/new")
            or set(query) != {"path", "prompt"} or len(query["path"]) != 1
            or len(query["prompt"]) != 1 or fingerprint not in query["prompt"][0]):
        raise RelayError("自动交接需要与最新进度匹配的新会话链接。")
    from .production import desktop_uri
    generation = re.search(r"；交接代际=([0-9a-f]{32})(?:；|$)", query["prompt"][0])
    if uri != desktop_uri(project, handoff_digest=fingerprint, generation=generation[1] if generation else None):
        raise RelayError("自动交接链接与指定项目不符。")
    root = state_dir(project)
    path = root / ("desktop-ui-" + digest(text + "\n" + uri) + ".json")
    with locked(root / "desktop.lock"):
        previous = load_json(path, {})
        if previous:
            return {"status": "already-sent-or-uncertain", "handoff_digest": fingerprint,
                    "manual_send_required": previous.get("status") != "sent-observed"}
        record = {"schema": 1, "status": "capturing-source", "handoff_digest": fingerprint,
                  "manual_send_required": True, "dispatch_started": False}
        save_json(path, record)
    try:
        source = actor("snapshot")
        expected = settings(source["settings"])
        identity = source["process_id"]
        if type(source.get("source_has_draft")) is not bool or source["source_has_draft"]:
            raise RelayError("源会话有未发送的草稿或状态不明，未打开新草稿。")
        record.update(status="opening-draft", dispatch_started=True,
                      settings_digest=digest(json.dumps(expected, sort_keys=True)))
        save_json(path, record)
        opener(uri)
        record["status"] = "verifying-draft"
        save_json(path, record)
        view = None
        for attempt in range(4):
            try:
                view = actor("inspect", prompt=query["prompt"][0], process_id=identity)
                break
            except RelayError:
                if attempt == 3:
                    raise
                time.sleep(0.2)
        actual = settings(view["settings"])
        if actual != expected:
            view = actor("synchronize", prompt=query["prompt"][0], process_id=identity, settings=expected)
            if settings(view["settings"]) != expected:
                raise RelayError("会话设置不一致，未发送草稿。")
        if digest(handoff(project)) != fingerprint:
            raise RelayError("准备期间交接文件发生变化，未发送草稿。")
        record["status"] = "sending-or-uncertain"
        save_json(path, record)
        result = actor("send", prompt=query["prompt"][0], process_id=identity, settings=expected)
        if result.get("status") == "send-invoked-unconfirmed":
            record["send_observation"] = send_observation(result.get("send_observation"))
        if result.get("status") != "sent-observed" or settings(result["settings"]) != expected:
            code = record.get("send_observation", "UI_OBSERVATION_UNAVAILABLE")
            raise RelayError("已请求发送，结果尚未确认（" + code + "）。请检查桌面客户端，不要重复发送。")
        confirmation = result.get("send_confirmation")
        if not isinstance(confirmation, str) or confirmation not in SEND_CONFIRMATIONS:
            raise RelayError("发送确认类别无效，已保留状态且不会自动重试。")
        record.update(status="sent-observed", manual_send_required=False,
                      send_confirmation=confirmation,
                      settings_verified=["model-and-reasoning", "permissions", "other-composer-controls"],
                      hidden_settings_clone_supported=False)
    except (RelayError, OSError, KeyError, TypeError) as exc:
        if record["status"] == "sending-or-uncertain" and "send_observation" not in record:
            record["send_observation"] = send_observation(exc.code if isinstance(exc, BridgeError) else None)
        record["status"] = "automatic-blocked-or-uncertain" if record["dispatch_started"] else "source-blocked"
        save_json(path, record)
        raise
    save_json(path, record)
    return record
