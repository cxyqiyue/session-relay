"""Offline protocol fixtures; none is a Desktop shutdown or cleanup proof."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from session_relay import core, hooks, lifecycle, production


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name).resolve() / "project"
        self.project.mkdir()
        self.text = "\n".join("## " + title + "\nVerified offline transfer fixture.\n" for title in core.SECTIONS)
        (self.project / "HANDOFF.md").write_text(self.text, encoding="utf-8")
        production.configure(self.project, auto_open=True, desktop_workspace=self.project.parent)

    def event(self, event, session="source", **extra):
        return {"hook_event_name": event, "session_id": session, "cwd": str(self.project), **extra}

    def fixture_verifier(self, value):
        return {"source": value["source"], "token": value["token"],
                "inflight_drained": True, "source_resume_fenced": True}

    def ready(self, source="source"):
        value = lifecycle.prepare(self.project, source)
        lifecycle.observe_end(self.project, source)
        return lifecycle.verify_shutdown(self.project, value["token"], self.fixture_verifier)

    def prompt(self, value):
        # Inject a fixture only into the offline hook payload. Never put a ticket in a URI.
        plain = parse_qs(urlparse(production.desktop_uri(self.project)).query)["prompt"][0]
        return plain + "；交接凭证=" + value["token"]

    def assert_execution_denied(self, event, result):
        if event == "PreToolUse":
            self.assertEqual(set(result), {"hookSpecificOutput"})
            self.assertEqual(result["hookSpecificOutput"]["hookEventName"], event)
            self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertTrue(result["hookSpecificOutput"]["permissionDecisionReason"].strip())
        elif event == "UserPromptSubmit":
            self.assertEqual(set(result), {"decision", "reason"})
            self.assertEqual(result["decision"], "block")
            self.assertTrue(result["reason"].strip())
        else:
            self.assertIs(result["continue"], False)

    def test_stop_retires_without_opening_and_end_does_not_drain(self):
        hooks.handle(self.event("PostToolUse", tool_use_id="first"), 1)
        (self.project / "HANDOFF.md").write_text(self.text + "Updated.\n", encoding="utf-8")
        with mock.patch.object(production, "dispatch") as dispatch:
            result = hooks.handle(self.event("Stop"), 1)
            self.assertIs(result["continue"], False)
            self.assertEqual(production.status(self.project)["transfer"]["phase"], "waiting-source-end")
            self.assertEqual(hooks.handle(self.event("SessionEnd")), {})
            self.assertEqual(production.status(self.project)["transfer"]["phase"], "waiting-drain")
            dispatch.assert_not_called()
        self.assertFalse(production.status(self.project)["transfer"]["drain_verified"])

    def test_missing_or_partial_shutdown_proof_cannot_dispatch_or_claim(self):
        value = lifecycle.prepare(self.project, "source")
        sender = mock.Mock()
        with self.assertRaises(core.RelayError):
            lifecycle.verify_shutdown(self.project, value["token"], self.fixture_verifier)
        lifecycle.observe_end(self.project, "source")
        for verifier in (None, lambda v: {}, lambda v: {**self.fixture_verifier(v), "inflight_drained": 1},
                         lambda v: {**self.fixture_verifier(v), "source": core.digest("different")}):
            with self.subTest(verifier=verifier), self.assertRaises(core.RelayError):
                lifecycle.verify_shutdown(self.project, value["token"], verifier)
        with self.assertRaises(core.RelayError):
            lifecycle.dispatch_once(self.project, value["token"], sender)
        with self.assertRaises(core.RelayError):
            lifecycle.claim(self.project, "target", value["token"])
        sender.assert_not_called()

    def test_source_and_unclaimed_sessions_are_fenced_at_execution_gates(self):
        lifecycle.prepare(self.project, "source")
        for event in ("Stop", "PreToolUse", "UserPromptSubmit", "PostToolUse"):
            for session in ("source", "other"):
                with self.subTest(event=event, session=session):
                    self.assert_execution_denied(event, hooks.handle(self.event(event, session)))

    def test_wrong_end_identity_cannot_advance_transfer(self):
        lifecycle.prepare(self.project, "source")
        hooks.handle(self.event("SessionEnd", "unrelated"))
        self.assertEqual(lifecycle.public_status(self.project)["phase"], "waiting-source-end")

    def test_resume_and_compaction_enforce_existing_owner_without_blocking_new_startup(self):
        value = self.ready()
        self.assertEqual(hooks.handle(self.event("SessionStart", "target", source="startup")), {})
        for source in ("resume", "compact"):
            for identity in ("source", "target"):
                result = hooks.handle(self.event("SessionStart", identity, source=source))
                self.assert_execution_denied("SessionStart", result)
        self.assert_execution_denied("PreCompact", hooks.handle(self.event("PreCompact")))
        lifecycle.dispatch_once(self.project, value["token"], lambda _: None)
        lifecycle.claim(self.project, "target", value["token"])
        for source in ("resume", "compact"):
            self.assertEqual(hooks.handle(self.event("SessionStart", "target", source=source)), {})
            self.assert_execution_denied("SessionStart", hooks.handle(self.event("SessionStart", source=source)))

    def test_compacted_continuation_gets_pending_notice_once_before_next_tool(self):
        hooks.handle(self.event("PreCompact", trigger="auto"))
        start = self.event("SessionStart", source="compact")
        result = hooks.handle(start)
        self.assertEqual(result["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn("HANDOFF.md", result["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(hooks.handle(start), {})
        self.assertEqual(production.status(self.project)["sessions"][0]["steps"], 0)
        self.assertEqual(hooks.handle(self.event("PostToolUse")), {})

    def test_target_can_claim_synchronously_during_sender_without_deadlock(self):
        value = self.ready()
        def sender(record):
            self.assertEqual(record["phase"], "dispatching")
            result = hooks.handle(self.event("UserPromptSubmit", "target", cwd=str(self.project.parent),
                                             prompt=self.prompt(record)))
            self.assertEqual(result, {})
        lifecycle.dispatch_once(self.project, value["token"], sender)
        self.assertEqual(lifecycle.public_status(self.project)["phase"], "claimed")
        self.assertEqual(hooks.hook_project(str(self.project.parent), "target"), self.project)
        self.assertEqual(hooks.handle(self.event("PreToolUse", "target")), {})
        self.assert_execution_denied("PreToolUse", hooks.handle(self.event("PreToolUse")))

    def test_concurrent_targets_have_one_owner_and_same_owner_can_replay(self):
        value = self.ready()
        lifecycle.dispatch_once(self.project, value["token"], lambda record: None)
        def attempt(index):
            try:
                lifecycle.claim(self.project, "target-" + str(index), value["token"])
                return index
            except core.RelayError:
                return None
        with ThreadPoolExecutor(max_workers=8) as pool:
            owners = [x for x in pool.map(attempt, range(16)) if x is not None]
        self.assertEqual(len(owners), 1)
        target = "target-" + str(owners[0])
        self.assertEqual(lifecycle.claim(self.project, target, value["token"])["phase"], "claimed")
        self.assertEqual(lifecycle.guard(self.project, target), {})

    def test_binding_failure_does_not_consume_the_claim(self):
        value = self.ready()
        lifecycle.dispatch_once(self.project, value["token"], lambda _: None)
        event = self.event("UserPromptSubmit", "target", cwd=str(self.project.parent), prompt=self.prompt(value))
        with mock.patch.object(hooks, "save_json", side_effect=OSError("binding unavailable")):
            with self.assertRaises(OSError):
                hooks.bind_prompt(event)
        self.assertEqual(lifecycle.public_status(self.project)["phase"], "awaiting-claim")
        self.assertTrue(lifecycle.guard(self.project, "target"))
        self.assertEqual(hooks.handle(event), {})
        self.assertEqual(lifecycle.public_status(self.project)["phase"], "claimed")

    def test_commit_failure_keeps_routing_fenced_until_valid_replay(self):
        value = self.ready()
        lifecycle.dispatch_once(self.project, value["token"], lambda _: None)
        event = self.event("UserPromptSubmit", "target", cwd=str(self.project.parent), prompt=self.prompt(value))
        with mock.patch.object(lifecycle, "save_json", side_effect=OSError("transfer unavailable")):
            with self.assertRaises(OSError):
                hooks.bind_prompt(event)
        self.assertEqual(hooks.hook_project(str(self.project.parent), "target"), self.project)
        self.assert_execution_denied("PreToolUse", hooks.handle({**event, "hook_event_name": "PreToolUse"}))
        self.assertEqual(lifecycle.public_status(self.project)["phase"], "awaiting-claim")
        self.assertEqual(hooks.handle(event), {})
        self.assertFalse(lifecycle.guard(self.project, "target"))
        self.assertTrue(lifecycle.guard(self.project, "source"))

    def test_changed_handoff_during_stop_cannot_retire_source(self):
        original = core.digest(core.handoff(self.project))
        lifecycle.write_handoff(self.project, self.text + "Updated.", "source")
        with self.assertRaises(core.RelayError):
            lifecycle.prepare(self.project, "source", expected_digest=original)
        self.assertFalse(lifecycle.guard(self.project, "source"))
        self.assertEqual(lifecycle.public_status(self.project)["phase"], "none")

    def test_handoff_writes_require_current_ownership_after_retirement(self):
        value = self.ready()
        changed = self.text + "Updated."
        for identity in ("source", "other", None):
            with self.assertRaises(core.RelayError):
                lifecycle.write_handoff(self.project, changed, identity)
        self.assertEqual(core.handoff(self.project), self.text)
        lifecycle.dispatch_once(self.project, value["token"], lambda _: None)
        lifecycle.claim(self.project, "target", value["token"])
        for identity in ("source", "other", None):
            with self.assertRaises(core.RelayError):
                lifecycle.write_handoff(self.project, changed, identity)
        lifecycle.write_handoff(self.project, changed, "target")
        self.assertEqual(core.handoff(self.project), changed)

    def test_dispatch_is_once_under_concurrency(self):
        value = self.ready()
        sender = mock.Mock()
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: lifecycle.dispatch_once(self.project, value["token"], sender), range(16)))
        sender.assert_called_once()
        self.assertEqual(sum(r["status"] == "dispatched-awaiting-claim" for r in results), 1)

    def test_uncertain_send_cannot_retry_but_matching_target_can_acknowledge(self):
        value = self.ready()
        sender = mock.Mock(side_effect=OSError("fixture failure"))
        with self.assertRaises(OSError):
            lifecycle.dispatch_once(self.project, value["token"], sender)
        self.assertEqual(lifecycle.public_status(self.project)["phase"], "dispatch-uncertain")
        self.assertEqual(lifecycle.dispatch_once(self.project, value["token"], sender)["status"],
                         "already-dispatched-or-uncertain")
        sender.assert_called_once()
        self.assertEqual(lifecycle.claim(self.project, "target", value["token"])["phase"], "claimed")

    def test_crashed_dispatch_reservation_is_not_retried(self):
        value = self.ready()
        with mock.patch.object(lifecycle, "_finish_dispatch", side_effect=OSError("fixture crash")):
            with self.assertRaises(OSError):
                lifecycle.dispatch_once(self.project, value["token"], lambda record: None)
        sender = mock.Mock()
        self.assertEqual(lifecycle.dispatch_once(self.project, value["token"], sender)["status"],
                         "already-dispatched-or-uncertain")
        sender.assert_not_called()

    def test_successful_claim_is_not_overwritten_by_sender_failure(self):
        value = self.ready()
        def sender(record):
            lifecycle.claim(self.project, "target", record["token"])
            raise OSError("fixture acknowledgement loss")
        with self.assertRaises(OSError):
            lifecycle.dispatch_once(self.project, value["token"], sender)
        self.assertEqual(lifecycle.public_status(self.project)["phase"], "claimed")

    def test_wrong_ticket_changed_handoff_and_stale_url_do_not_claim(self):
        value = self.ready()
        lifecycle.dispatch_once(self.project, value["token"], lambda record: None)
        with self.assertRaises(core.RelayError):
            lifecycle.claim(self.project, "target", "0" * 32)
        legacy = parse_qs(urlparse(production.desktop_uri(self.project)).query)["prompt"][0]
        with self.assertRaises(core.RelayError):
            hooks.handle(self.event("UserPromptSubmit", "target", cwd=str(self.project.parent), prompt=legacy))
        (self.project / "HANDOFF.md").write_text(self.text + "Unexpected change.\n", encoding="utf-8")
        with self.assertRaises(core.RelayError):
            lifecycle.claim(self.project, "target", value["token"])
        self.assertEqual(lifecycle.public_status(self.project)["phase"], "awaiting-claim")

    def test_retired_sources_stay_fenced_across_generations(self):
        first = self.ready()
        lifecycle.dispatch_once(self.project, first["token"], lambda record: None)
        lifecycle.claim(self.project, "second", first["token"])
        (self.project / "HANDOFF.md").write_text(self.text + "Next generation.\n", encoding="utf-8")
        second = self.ready("second")
        lifecycle.dispatch_once(self.project, second["token"], lambda record: None)
        lifecycle.claim(self.project, "third", second["token"])
        for session in ("source", "second"):
            self.assertIs(lifecycle.guard(self.project, session)["continue"], False)
        self.assertEqual(lifecycle.guard(self.project, "third"), {})

    def test_failed_prepare_keeps_source_retired(self):
        original = lifecycle.save_json
        def fail_transfer(path, value):
            if path.name == "transfer.json":
                raise OSError("fixture disk failure")
            original(path, value)
        with mock.patch.object(lifecycle, "save_json", side_effect=fail_transfer), self.assertRaises(OSError):
            lifecycle.prepare(self.project, "source")
        self.assertIs(lifecycle.guard(self.project, "source")["continue"], False)
        self.assertIs(lifecycle.guard(self.project, "other")["continue"], False)
        self.assertEqual(lifecycle.public_status(self.project)["phase"], "recovery-required")
        with self.assertRaises(core.RelayError):
            lifecycle.prepare(self.project, "source")
        with self.assertRaises(core.RelayError):
            lifecycle.prepare(self.project, "other")

    def test_ticket_for_another_project_cannot_claim(self):
        value = self.ready()
        lifecycle.dispatch_once(self.project, value["token"], lambda record: None)
        other = self.project.parent / "other-project"
        other.mkdir()
        (other / "HANDOFF.md").write_text(self.text, encoding="utf-8")
        production.configure(other)
        other_transfer = lifecycle.prepare(other, "other-source")
        with self.assertRaises(core.RelayError):
            lifecycle.claim(other, "target", value["token"])
        self.assertNotEqual(value["token"], other_transfer["token"])
        self.assertEqual(lifecycle.public_status(other)["phase"], "waiting-source-end")

    def test_existing_other_project_binding_cannot_consume_ticket(self):
        value = self.ready()
        lifecycle.dispatch_once(self.project, value["token"], lambda record: None)
        workspace_state = core.state_dir(self.project.parent)
        core.save_json(workspace_state / ("binding-" + core.digest("target") + ".json"),
                       {"schema": 1, "project": (self.project.parent / "other").as_posix()})
        with self.assertRaises(core.RelayError):
            hooks.bind_prompt(self.event("UserPromptSubmit", "target", cwd=str(self.project.parent),
                                         prompt=self.prompt(value)))
        self.assertEqual(lifecycle.public_status(self.project)["phase"], "awaiting-claim")

    def test_public_status_omits_credentials_and_session_identities(self):
        value = lifecycle.prepare(self.project, "source")
        core.save_json(self.project / ".session-relay/receipt-legacy.json",
                       {"status": "dispatched", "thread_id": "private-thread", "turn_id": "private-turn"})
        uri = production.desktop_uri(self.project)
        self.assertNotIn(value["token"], uri)
        public = json.dumps(production.status(self.project))
        for private in (value["token"], value["source"], self.project.as_posix(), self.text, "private-thread", "private-turn"):
            self.assertNotIn(private, public)
        self.assertIn("waiting-source-end", public)

    def test_corrupt_state_cannot_silently_remove_ownership(self):
        value = lifecycle.prepare(self.project, "source")
        for changed in ({}, {**value, "source_ended": True}, {**value, "phase": "claimed"},
                        {**value, "drain_verified": 1}, {**value, "unexpected": "private"}):
            core.save_json(self.project / ".session-relay/transfer.json", changed)
            with self.subTest(changed=changed), self.assertRaises(core.RelayError):
                lifecycle.guard(self.project, "other")

    def test_hook_execution_gate_errors_deny_without_echoing_payload(self):
        environment = dict(os.environ, PYTHONUTF8="0", PYTHONIOENCODING="cp1252")
        for event in ("PreToolUse", "UserPromptSubmit", "Stop", "PreCompact", "SessionStart"):
            payload = self.event(event, cwd="private-nonexistent-cwd")
            result = subprocess.run([sys.executable, str(ROOT / "scripts/relay.py"), "hook"],
                                    input=json.dumps(payload), env=environment, capture_output=True,
                                    text=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assert_execution_denied(event, json.loads(result.stdout))
            self.assertNotIn("private-nonexistent", result.stdout + result.stderr)


class CooperativeTests(unittest.TestCase):
    setUp = LifecycleTests.setUp
    event = LifecycleTests.event
    assert_execution_denied = LifecycleTests.assert_execution_denied

    def prepare(self, source="source"):
        return lifecycle.prepare(self.project, source, cooperative=True)

    def prompt(self, value):
        return parse_qs(urlparse(production.desktop_uri(self.project,
                        generation=value["generation"])).query)["prompt"][0]

    def claim(self, value, session="target"):
        return hooks.handle(self.event("UserPromptSubmit", session, cwd=str(self.project.parent),
                                       prompt=self.prompt(value)))

    def test_stop_waits_for_fresh_valid_document_then_dispatches_and_binds_target(self):
        from session_relay import ui
        with mock.patch.object(production.sys, "platform", "win32"):
            production.configure(self.project, auto_open=True, auto_send=True)
        calls = []
        def sender(project, uri, opener):
            calls.append(uri)
            value = lifecycle.read_transfer(project / ".session-relay")
            self.assertEqual(value["schema"], 2)
            self.assertEqual(self.claim(value), {})
            return {"status": "sent-observed"}
        with mock.patch.object(production.sys, "platform", "win32"), mock.patch.object(ui, "automatic_once", side_effect=sender):
            hooks.handle(self.event("PostToolUse", tool_use_id="first"), 1)
            self.assertEqual(hooks.handle(self.event("Stop"), 1)["decision"], "block")
            self.assertEqual(calls, [])
            (self.project / "HANDOFF.md").write_text("invalid", encoding="utf-8")
            hooks.handle(self.event("Stop", stop_hook_active=True), 1)
            self.assertEqual(calls, [])
            (self.project / "HANDOFF.md").write_text(self.text + "Updated.", encoding="utf-8")
            self.assertFalse(hooks.handle(self.event("Stop"), 1)["continue"])
            self.assertEqual(len(calls), 1)
            self.assert_execution_denied("Stop", hooks.handle(self.event("Stop"), 1))
        self.assertEqual(hooks.hook_project(str(self.project.parent), "target"), self.project)
        hooks.handle(self.event("PostToolUse", "target", tool_use_id="new"), 95)
        counter = core.load_json(self.project / (".session-relay/" + core.digest("target") + ".json"), {})
        self.assertEqual(counter["steps"], 1)
        self.assertFalse(counter["due"])

    def test_two_generations_sync_claim_and_late_failure_do_not_overwrite_new_transfer(self):
        first = self.prepare()
        def sender(value):
            self.assertEqual(self.claim(value), {})
            lifecycle.write_handoff(self.project, self.text + "Second generation.", "target")
            second = self.prepare("target")
            lifecycle.dispatch_once(self.project, second["token"], lambda record: self.claim(record, "third"))
            raise OSError("late acknowledgement loss")
        with self.assertRaises(OSError):
            lifecycle.dispatch_once(self.project, first["token"], sender)
        self.assertEqual(lifecycle.public_status(self.project)["phase"], "claimed")
        self.assertFalse(lifecycle.guard(self.project, "third"))
        for retired in ("source", "target"):
            self.assertTrue(lifecycle.guard(self.project, retired))
        self.assertFalse(lifecycle.public_status(self.project)["source_ended"])
        self.assertFalse(lifecycle.public_status(self.project)["drain_verified"])

    def test_public_generation_is_required_and_stale_or_wrong_digest_cannot_claim(self):
        value = self.prepare()
        with self.assertRaises(core.RelayError):
            self.claim(value)  # Not reserved yet.
        lifecycle.dispatch_once(self.project, value["token"], lambda _: None)
        original = self.prompt(value)
        for prompt in (original.replace(value["generation"], "0" * 32),
                       original.replace(value["handoff_digest"], "0" * 64),
                       original.split("；交接代际=")[0]):
            with self.subTest(prompt=prompt), self.assertRaises(core.RelayError):
                hooks.bind_prompt(self.event("UserPromptSubmit", "target",
                                            cwd=str(self.project.parent), prompt=prompt))
        self.assertEqual(self.claim(value), {})
        with self.assertRaises(core.RelayError):
            self.claim(value, "other")
        lifecycle.write_handoff(self.project, self.text + "Next.", "target")
        second = self.prepare("target")
        lifecycle.dispatch_once(self.project, second["token"], lambda _: None)
        with self.assertRaises(core.RelayError):
            lifecycle.claim(self.project, "third", generation=value["generation"],
                            expected_digest=second["handoff_digest"])
        self.assertNotIn(value["token"], original)

    def test_concurrent_claim_uncertainty_and_binding_failure(self):
        value = self.prepare()
        with self.assertRaises(OSError):
            lifecycle.dispatch_once(self.project, value["token"], mock.Mock(side_effect=OSError()))
        sender = mock.Mock()
        lifecycle.dispatch_once(self.project, value["token"], sender)
        sender.assert_not_called()
        with mock.patch.object(hooks, "save_json", side_effect=OSError()), self.assertRaises(OSError):
            self.claim(value)
        def attempt(index):
            try:
                self.claim(value, "target-" + str(index))
                return True
            except core.RelayError:
                return False
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(attempt, range(16))), 1)

    def test_schema2_cannot_forge_shutdown_or_convert_legacy_state(self):
        value = self.prepare()
        lifecycle.observe_end(self.project, "source")
        self.assertFalse(lifecycle.public_status(self.project)["source_ended"])
        for change in ({"source_ended": True}, {"drain_verified": True}, {"generation": False},
                       {"phase": "waiting-drain"}):
            core.save_json(self.project / ".session-relay/transfer.json", {**value, **change})
            with self.assertRaises(core.RelayError):
                lifecycle.guard(self.project, "target")


if __name__ == "__main__":
    unittest.main()
