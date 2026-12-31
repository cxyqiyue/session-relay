"""Local single-dispatch transfers with strict and cooperative stop semantics."""
import re
import uuid

from .core import (RelayError, atomic_write, digest, handoff, linklike, load_json, locked,
                   save_json, state_dir, validate)

PHASES = {"waiting-source-end", "waiting-drain", "ready", "dispatching",
          "dispatch-uncertain", "awaiting-claim", "claimed"}
STOP_REASON = "此会话已交出或尚未取得项目执行权。请停止执行项目任务。"


def denied():
    return {"continue": False, "stopReason": STOP_REASON}


def session_hash(session):
    if not isinstance(session, str) or not 1 <= len(session) <= 4096:
        raise RelayError("缺少有效的源会话或目标会话标识。")
    return digest(session)


def is_hash(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def is_token(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value) is not None


def read_transfer(root):
    value = load_json(root / "transfer.json", {})
    if not value and not (root / "transfer.json").exists():
        return value
    schema = value.get("schema")
    fields = {"schema", "token", "source", "target", "handoff_digest",
              "phase", "source_ended", "drain_verified"}
    if schema == 2:
        fields.add("generation")
    if (set(value) != fields
            or type(schema) is not int or schema not in (1, 2)
            or schema == 2 and not is_token(value.get("generation"))
            or not is_token(value["token"]) or not is_hash(value["source"])
            or not is_hash(value["handoff_digest"])
            or not isinstance(value["phase"], str) or value["phase"] not in PHASES
            or type(value["source_ended"]) is not bool or type(value["drain_verified"]) is not bool
            or (value["target"] is not None and not is_hash(value["target"]))):
        raise RelayError("本地交接记录无效，项目仍暂停执行。")
    phase = value["phase"]
    ended = schema == 1 and phase != "waiting-source-end"
    drained = schema == 1 and phase not in {"waiting-source-end", "waiting-drain"}
    if (value["source_ended"] != ended or value["drain_verified"] != drained
            or schema == 2 and phase in {"waiting-source-end", "waiting-drain"}
            or (phase == "claimed") != (value["target"] is not None)
            or value["target"] == value["source"]):
        raise RelayError("本地交接记录不一致，项目仍暂停执行。")
    return value


def require_current(project, value, token):
    if not value or not is_token(token) or value["token"] != token:
        raise RelayError("交接标识不符，未授予执行权。")
    if digest(handoff(project)) != value["handoff_digest"]:
        raise RelayError("封存后交接文件发生变化，未授予执行权。")


def guard(project, session):
    """Supplementary hook fence; not an OS sandbox or an in-flight job drain."""
    key = session_hash(session)
    root = project / ".session-relay"
    if linklike(root):
        raise RelayError("交接状态目录不能是链接。")
    if not root.exists():
        return {}
    root = state_dir(project)
    with locked(root / "transfer.lock"):
        # Keep this tombstone across subsequent transfers and handoff edits.
        if (root / ("retired-" + key + ".json")).exists():
            return denied()
        value = read_transfer(root)
        if (not value and next(root.glob("retired-*.json"), None) is not None
                or value and (value["phase"] != "claimed" or value["target"] != key)):
            return denied()
    return {}


def retired(project, session):
    root = project / ".session-relay"
    if linklike(root):
        raise RelayError("交接状态目录不能是链接。")
    return (root / ("retired-" + session_hash(session) + ".json")).exists()


def write_handoff(project, text, session):
    """Serialize CLI writes with retirement. A live transfer owns its document."""
    text = validate(text)
    root = state_dir(project)
    with locked(root / "transfer.lock"):
        value = read_transfer(root)
        if value:
            if (value["phase"] != "claimed" or value["target"] != session_hash(session)
                    or retired(project, session)):
                raise RelayError("交接后只有当前接管者可以更新交接文件。")
        elif next(root.glob("retired-*.json"), None) is not None:
            raise RelayError("交接记录不完整，已阻止改写交接文件。")
        atomic_write(project / "HANDOFF.md", text)


def prepare(project, session, *, expected_digest=None, cooperative=False):
    """Retire before dispatch. Schema 2 never asserts shutdown or job drainage."""
    key = session_hash(session)
    root = state_dir(project)
    with locked(root / "transfer.lock"):
        fingerprint = digest(handoff(project))
        if expected_digest is not None and fingerprint != expected_digest:
            raise RelayError("封存前交接文件发生变化，未开始交接。")
        previous = read_transfer(root)
        if previous and previous["source"] == key:
            require_current(project, previous, previous["token"])
            return previous
        if ((root / ("retired-" + key + ".json")).exists()
                or not previous and next(root.glob("retired-*.json"), None) is not None
                or previous and (previous["phase"] != "claimed" or previous["target"] != key)):
            raise RelayError("已有其他交接正在进行，或源会话已封存。")
        value = {"schema": 1, "token": uuid.uuid4().hex, "source": key, "target": None,
                 "handoff_digest": fingerprint, "phase": "waiting-source-end",
                 "source_ended": False, "drain_verified": False}
        if cooperative:
            value.update(schema=2, generation=uuid.uuid4().hex, phase="ready")
        # A crash between these writes must keep the source retired.
        save_json(root / ("retired-" + key + ".json"), {"schema": 1, "token": value["token"]})
        save_json(root / "transfer.json", value)
        return value


def observe_end(project, session):
    """Record a supplied SessionEnd event. It does not prove command cleanup."""
    key = session_hash(session)
    root = state_dir(project)
    with locked(root / "transfer.lock"):
        value = read_transfer(root)
        if not value or value["source"] != key or value["schema"] == 2:
            return
        if value["phase"] == "waiting-source-end":
            value.update(source_ended=True, phase="waiting-drain")
            save_json(root / "transfer.json", value)


def verify_shutdown(project, token, verifier=None):
    """Adapter boundary, used only by offline fixtures until a host adapter exists."""
    root = state_dir(project)
    with locked(root / "transfer.lock"):
        value = read_transfer(root)
        require_current(project, value, token)
        if value["phase"] != "waiting-drain":
            raise RelayError("请先等待源会话的结束通知，再核验退出状态。")
    if verifier is None:
        raise RelayError("缺少能够确认源会话已终止且后台任务已退出的宿主接口。")
    proof = verifier(dict(value))
    expected = {"source": value["source"], "token": token,
                "inflight_drained": True, "source_resume_fenced": True}
    if (not isinstance(proof, dict) or proof != expected
            or proof.get("inflight_drained") is not True or proof.get("source_resume_fenced") is not True):
        raise RelayError("宿主未能确认源会话及在途任务已退出。")
    with locked(root / "transfer.lock"):
        value = read_transfer(root)
        require_current(project, value, token)
        if value["phase"] != "waiting-drain":
            raise RelayError("核验退出状态时交接记录发生变化。")
        value.update(drain_verified=True, phase="ready")
        save_json(root / "transfer.json", value)
    return value


def dispatch_once(project, token, sender):
    """Reserve before invoking an adapter; never retry an uncertain dispatch."""
    root = state_dir(project)
    with locked(root / "transfer.lock"):
        value = read_transfer(root)
        require_current(project, value, token)
        if value["phase"] in {"dispatching", "dispatch-uncertain", "awaiting-claim", "claimed"}:
            return {"status": "already-dispatched-or-uncertain"}
        if value["phase"] != "ready":
            raise RelayError("尚未确认源会话及后台任务全部退出。")
        value["phase"] = "dispatching"
        save_json(root / "transfer.json", value)
    # Target UserPromptSubmit may synchronously claim during sender().
    try:
        sender(dict(value))
    except BaseException:
        _finish_dispatch(root, token, "dispatch-uncertain")
        raise
    _finish_dispatch(root, token, "awaiting-claim")
    return {"status": "dispatched-awaiting-claim"}


def _finish_dispatch(root, token, phase):
    with locked(root / "transfer.lock"):
        value = read_transfer(root)
        # A claimed target may already have prepared the next transfer.
        if value and value["token"] == token and value["phase"] == "dispatching":
            value["phase"] = phase
            save_json(root / "transfer.json", value)


def claim(project, session, token=None, *, generation=None, expected_digest=None, persist_binding=None):
    key = session_hash(session)
    root = state_dir(project)
    with locked(root / "transfer.lock"):
        value = read_transfer(root)
        if generation is not None:
            if (not value or value["schema"] != 2 or not is_token(generation)
                    or value["generation"] != generation or token is not None
                    or expected_digest != value["handoff_digest"]):
                raise RelayError("接续代际或摘要不符，未授予执行权。")
            require_current(project, value, value["token"])
        else:
            if value and value["schema"] == 2:
                raise RelayError("协作交接需要当前代际和摘要。")
            require_current(project, value, token)
        if (key == value["source"] or (root / ("retired-" + key + ".json")).exists()
                or value["phase"] not in {"dispatching", "dispatch-uncertain", "awaiting-claim", "claimed"}
                or value["target"] not in (None, key)):
            raise RelayError("旧任务尚未全部退出，或已有其他会话接管项目。")
        # The outer workspace binding lock is held by the hook. Until the final
        # write succeeds a durable mapping routes to a still-fenced project.
        if persist_binding is not None:
            persist_binding()
        if value["phase"] == "claimed":
            return value
        value.update(target=key, phase="claimed")
        save_json(root / "transfer.json", value)
    return value


def public_status(project):
    root = project / ".session-relay"
    if linklike(root):
        raise RelayError("交接状态目录不能是链接。")
    if not root.exists():
        return {"phase": "none"}
    root = state_dir(project)
    with locked(root / "transfer.lock"):
        value = read_transfer(root)
        return ({**{k: value[k] for k in ("phase", "source_ended", "drain_verified", "handoff_digest")},
                 "mode": "cooperative" if value["schema"] == 2 else "strict"}
                if value else {"phase": "recovery-required"
                               if next(root.glob("retired-*.json"), None) is not None else "none"})
