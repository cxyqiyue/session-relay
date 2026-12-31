import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from session_relay import core, production, ui, lifecycle


class UiRelayTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name).resolve()
        self.text = "\n".join("## " + title + "\nVerified UI fixture.\n" for title in core.SECTIONS)
        (self.project / "HANDOFF.md").write_text(self.text, encoding="utf-8")
        self.uri = production.desktop_uri(self.project)
        self.profile = {"model": ["Example model", "High"], "permissions": ["Default"], "other_controls": []}
        self.calls = []
        self.opened = []

    def actor(self, action, **fields):
        self.calls.append((action, fields))
        return {"schema": 1, "status": "sent-observed" if action == "send" else "inspected",
                "send_confirmation": "original-composer-cleared",
                "process_id": 100, "settings": copy.deepcopy(self.profile), "source_has_draft": False}

    def run_relay(self, actor=None):
        return ui.automatic_once(self.project, self.uri, self.opened.append, actor or self.actor)

    def test_success_verifies_prompt_settings_and_sends_once(self):
        result = self.run_relay()
        self.assertEqual(result["status"], "sent-observed")
        self.assertEqual(result["send_confirmation"], "original-composer-cleared")
        self.assertFalse(result["manual_send_required"])
        self.assertEqual([call[0] for call in self.calls], ["snapshot", "inspect", "send"])
        self.assertIn(core.digest(self.text), self.calls[-1][1]["prompt"])
        self.assertEqual(self.calls[-1][1]["settings"], self.profile)
        self.assertEqual(len(self.opened), 1)
        self.assertEqual(self.run_relay()["status"], "already-sent-or-uncertain")
        self.assertEqual(len(self.calls), 3)

    def test_different_settings_are_synchronized_then_reverified(self):
        def actor(action, **fields):
            result = self.actor(action, **fields)
            if action == "inspect":
                result["settings"]["model"] = ["Different"]
            return result
        self.assertEqual(self.run_relay(actor)["status"], "sent-observed")
        self.assertEqual([call[0] for call in self.calls], ["snapshot", "inspect", "synchronize", "send"])

    def test_unresolved_settings_mismatch_leaves_draft_unsent(self):
        def actor(action, **fields):
            result = self.actor(action, **fields)
            if action in {"inspect", "synchronize"}:
                result["settings"]["permissions"] = ["Unexpected permissions"]
            return result
        with self.assertRaises(core.RelayError):
            self.run_relay(actor)
        self.assertNotIn("send", [call[0] for call in self.calls])
        self.assertEqual(self.run_relay()["status"], "already-sent-or-uncertain")
        self.assertEqual(len(self.opened), 1)

    def test_source_draft_prevents_switching_or_sending(self):
        def actor(action, **fields):
            result = self.actor(action, **fields)
            result["source_has_draft"] = True
            return result
        with self.assertRaises(core.RelayError):
            self.run_relay(actor)
        self.assertEqual(self.opened, [])
        self.assertEqual([call[0] for call in self.calls], ["snapshot"])
        self.assertEqual(self.run_relay()["status"], "already-sent-or-uncertain")

    def test_changed_handoff_during_ui_work_is_not_sent(self):
        def actor(action, **fields):
            result = self.actor(action, **fields)
            if action == "inspect":
                (self.project / "HANDOFF.md").write_text(self.text + "Changed.\n", encoding="utf-8")
            return result
        with self.assertRaises(core.RelayError):
            self.run_relay(actor)
        self.assertNotIn("send", [call[0] for call in self.calls])

    def test_wrong_composer_is_never_sent_and_inspect_retries_are_bounded(self):
        def actor(action, **fields):
            if action == "inspect":
                self.calls.append((action, fields))
                raise core.RelayError("PINNED_PROMPT_NOT_PRESENT")
            return self.actor(action, **fields)
        with mock.patch.object(ui.time, "sleep"), self.assertRaises(core.RelayError):
            self.run_relay(actor)
        self.assertEqual([call[0] for call in self.calls].count("inspect"), 4)
        self.assertNotIn("send", [call[0] for call in self.calls])

    def test_send_uncertainty_is_not_retried(self):
        def actor(action, **fields):
            result = self.actor(action, **fields)
            if action == "send":
                result["status"] = "send-invoked-unconfirmed"
                result["send_observation"] = "COMPOSER_UNAVAILABLE_OR_AMBIGUOUS"
            return result
        with self.assertRaisesRegex(core.RelayError, "COMPOSER_UNAVAILABLE_OR_AMBIGUOUS"):
            self.run_relay(actor)
        receipt = json.loads(next((self.project / ".session-relay").glob("desktop-ui-*.json")).read_text())
        self.assertEqual(receipt["send_observation"], "COMPOSER_UNAVAILABLE_OR_AMBIGUOUS")
        self.assertTrue(self.run_relay()["manual_send_required"])
        self.assertEqual([call[0] for call in self.calls].count("send"), 1)

    def test_unknown_observation_is_never_written_or_echoed(self):
        def actor(action, **fields):
            result = self.actor(action, **fields)
            if action == "send":
                result.update(status="send-invoked-unconfirmed", send_observation="private control content")
            return result
        with self.assertRaisesRegex(core.RelayError, "UI_OBSERVATION_UNAVAILABLE") as caught:
            self.run_relay(actor)
        receipt = next((self.project / ".session-relay").glob("desktop-ui-*.json")).read_text()
        self.assertNotIn("private control content", receipt + str(caught.exception))
        self.assertEqual(json.loads(receipt)["send_observation"], "UI_OBSERVATION_UNAVAILABLE")

    def test_bridge_limits_observation_to_fixed_codes(self):
        for code in (*ui.SEND_OBSERVATIONS, None, [], "private error"):
            response = self.actor("send")
            response.update(status="send-invoked-unconfirmed", send_observation=code)
            result = subprocess.CompletedProcess([], 0, json.dumps(response).encode("utf-8"), b"")
            with self.subTest(code=code), mock.patch.object(ui.sys, "platform", "win32"), \
                    mock.patch.object(ui.subprocess, "run", return_value=result):
                value = ui.bridge("send")
            expected = code if isinstance(code, str) and code in ui.SEND_OBSERVATIONS else "UI_OBSERVATION_UNAVAILABLE"
            self.assertEqual(value["send_observation"], expected)

    def test_confirmation_requires_fixed_evidence_category_and_is_written_once(self):
        for confirmation in (*ui.SEND_CONFIRMATIONS, None, [], "private control content"):
            response = self.actor("send")
            response["send_confirmation"] = confirmation
            completed = subprocess.CompletedProcess([], 0, json.dumps(response).encode(), b"")
            valid = isinstance(confirmation, str) and confirmation in ui.SEND_CONFIRMATIONS
            with self.subTest(confirmation=confirmation), mock.patch.object(ui.sys, "platform", "win32"), \
                    mock.patch.object(ui.subprocess, "run", return_value=completed):
                if valid:
                    self.assertEqual(ui.bridge("send")["send_confirmation"], confirmation)
                else:
                    with self.assertRaises(core.RelayError) as caught:
                        ui.bridge("send")
                    self.assertNotIn("private control content", str(caught.exception))

    def test_rendered_prompt_confirmation_persists_only_approved_category(self):
        def actor(action, **fields):
            value = self.actor(action, **fields)
            value["send_confirmation"] = "rendered-pinned-prompt"
            return value
        self.assertEqual(self.run_relay(actor)["send_confirmation"], "rendered-pinned-prompt")
        receipt = json.loads(next((self.project / ".session-relay").glob("desktop-ui-*.json")).read_text())
        self.assertEqual(receipt["send_confirmation"], "rendered-pinned-prompt")
        self.run_relay(actor)
        self.assertEqual([call[0] for call in self.calls].count("send"), 1)

    def test_untrusted_confirmation_blocks_success_without_leaking_or_retrying(self):
        def actor(action, **fields):
            value = self.actor(action, **fields)
            value["send_confirmation"] = "private control content"
            return value
        with self.assertRaises(core.RelayError):
            self.run_relay(actor)
        receipt = next((self.project / ".session-relay").glob("desktop-ui-*.json")).read_text()
        self.assertNotIn("private control content", receipt)
        self.assertEqual(json.loads(receipt)["status"], "automatic-blocked-or-uncertain")
        self.run_relay(actor)
        self.assertEqual([call[0] for call in self.calls].count("send"), 1)

    def test_missing_settings_or_unofficial_uri_prevents_opening(self):
        with self.assertRaises(core.RelayError):
            ui.automatic_once(self.project, self.uri.replace("codex://threads", "other://threads"), self.opened.append, self.actor)
        for profile in ({}, {**self.profile, "model": []}, {**self.profile, "permissions": "Default"}):
            with self.subTest(profile=profile), self.assertRaises(core.RelayError):
                ui.settings(profile)
        self.assertEqual(self.opened, [])

    def test_bridge_uses_hidden_local_process_and_stdin_not_shell_arguments(self):
        response = self.actor("snapshot")
        result = subprocess.CompletedProcess([], 0, json.dumps(response).encode("utf-8"), b"")
        with mock.patch.object(ui.sys, "platform", "win32"), mock.patch.object(ui.subprocess, "run", return_value=result) as run:
            self.assertEqual(ui.bridge("inspect", prompt="private pinned text")["settings"], self.profile)
        arguments, options = run.call_args.args[0], run.call_args.kwargs
        self.assertNotIn("private pinned text", " ".join(arguments))
        self.assertIn(b"private pinned text", options["input"])
        self.assertEqual(options["creationflags"], 0x08000000)
        self.assertNotIn("shell", options)

    def test_bridge_refuses_malformed_output_without_echoing_it(self):
        for data in (b"private unstructured error", b"\xff", b"{}"):
            result = subprocess.CompletedProcess([], 1, data, b"private stderr")
            with mock.patch.object(ui.sys, "platform", "win32"), mock.patch.object(ui.subprocess, "run", return_value=result):
                with self.subTest(data=data), self.assertRaises(core.RelayError) as caught:
                    ui.bridge("snapshot")
                self.assertNotIn("private", str(caught.exception))

    def test_bridge_transport_failures_are_classified_without_echoing_output(self):
        failures = ((subprocess.TimeoutExpired("private command", 25, output=b"private output",
                                               stderr=b"private stderr"), "UI_BRIDGE_TIMEOUT"),
                    (OSError("private path"), "UI_BRIDGE_UNAVAILABLE"))
        for failure, expected in failures:
            with self.subTest(expected=expected), mock.patch.object(ui.sys, "platform", "win32"), \
                    mock.patch.object(ui.subprocess, "run", side_effect=failure):
                with self.assertRaises(ui.BridgeError) as caught:
                    ui.bridge("send")
                self.assertEqual(caught.exception.code, expected)
                self.assertNotIn("private", str(caught.exception))
        for output in (b"private output", b" " * 32769, b"\xff"):
            completed = subprocess.CompletedProcess([], 0, output, b"private stderr")
            with self.subTest(size=len(output)), mock.patch.object(ui.sys, "platform", "win32"), \
                    mock.patch.object(ui.subprocess, "run", return_value=completed):
                with self.assertRaises(ui.BridgeError) as caught:
                    ui.bridge("send")
                self.assertEqual(caught.exception.code, "UI_BRIDGE_OUTPUT_INVALID")
                self.assertNotIn("private", str(caught.exception))

    def test_send_bridge_failure_receipt_is_bounded_and_never_retried(self):
        failures = ((ui.BridgeError("UI_BRIDGE_TIMEOUT"), "UI_BRIDGE_TIMEOUT"),
                    (ui.BridgeError("UI_BRIDGE_OUTPUT_INVALID"), "UI_BRIDGE_OUTPUT_INVALID"),
                    (ui.BridgeError("UI_BRIDGE_UNAVAILABLE"), "UI_BRIDGE_UNAVAILABLE"),
                    (core.RelayError("private exception"), "UI_OBSERVATION_UNAVAILABLE"))
        for failure, expected in failures:
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as temporary:
                project = Path(temporary).resolve()
                (project / "HANDOFF.md").write_text(self.text, encoding="utf-8")
                calls = []
                def actor(action, **fields):
                    calls.append(action)
                    if action == "send":
                        raise failure
                    return self.actor(action, **fields)
                with self.assertRaises(core.RelayError):
                    ui.automatic_once(project, production.desktop_uri(project), self.opened.append, actor)
                receipt = next((project / ".session-relay").glob("desktop-ui-*.json")).read_text()
                self.assertEqual(json.loads(receipt)["send_observation"], expected)
                self.assertEqual(json.loads(receipt)["status"], "automatic-blocked-or-uncertain")
                self.assertNotIn("private", receipt)
                ui.automatic_once(project, production.desktop_uri(project), self.opened.append, actor)
                self.assertEqual(calls.count("send"), 1)

    def test_auto_send_requires_explicit_project_options_and_identity(self):
        with mock.patch.object(production.sys, "platform", "win32"):
            for options in ({}, {"auto_send": True}, {"auto_open": True}):
                production.configure(self.project, auto_open=options.get("auto_open", False),
                                     auto_send=options.get("auto_send", False))
                with mock.patch.object(ui, "automatic_once") as relay, self.assertRaises(core.RelayError):
                    production.open_once(self.project, automatic=True, source_session="source")
                relay.assert_not_called()
            production.configure(self.project, auto_open=True, auto_send=True)
            with mock.patch.object(ui, "bridge", side_effect=self.actor):
                result = production.open_once(self.project, opener=self.opened.append, source_session="source")
                self.assertEqual(result["status"], "sent-observed")
                production.open_once(self.project, opener=self.opened.append, source_session="source")
            self.assertEqual(len(self.opened), 1)
            self.assertEqual(lifecycle.public_status(self.project)["phase"], "awaiting-claim")
            self.assertTrue(lifecycle.guard(self.project, "source"))

    def test_wrong_project_prompt_with_same_digest_is_rejected(self):
        with self.assertRaises(core.RelayError):
            ui.automatic_once(self.project, self.uri.replace("prompt=", "prompt=wrong"),
                              self.opened.append, self.actor)
        self.assertEqual(self.opened, [])


if __name__ == "__main__":
    unittest.main()
