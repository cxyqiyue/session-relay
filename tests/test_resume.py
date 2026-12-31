"""Offline coverage of the hook-independent cooperative entry point."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from session_relay import core, hooks, lifecycle, production, ui
from session_relay.cli import main


class ResumeCommandTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve()
        self.project = self.workspace / "project"
        self.project.mkdir()
        self.text = "\n".join("## " + title + "\nOffline verified fact.\n" for title in core.SECTIONS)
        (self.project / "HANDOFF.md").write_bytes(self.text.replace("\n", "\r\n").encode("utf-8-sig"))
        production.configure(self.project, desktop_workspace=self.workspace)
        for patch in (mock.patch.dict(os.environ, CODEX_THREAD_ID="target-fixture"),
                      mock.patch.object(Path, "cwd", return_value=self.workspace)):
            patch.start()
            self.addCleanup(patch.stop)

    def prepared(self, cooperative=True):
        value = lifecycle.prepare(self.project, "source-fixture", cooperative=cooperative)
        if cooperative:
            lifecycle.dispatch_once(self.project, value["token"], lambda _: None)
        return value

    def arguments(self, value):
        return ["--project", str(self.project), "resume", "--handoff", str(self.project / "HANDOFF.md"),
                "--expected-digest", value["handoff_digest"], "--generation", value.get("generation", "0" * 32)]

    def test_cli_claims_normalized_pin_and_replays_without_recording_hook_or_counter(self):
        value = self.prepared()
        before = (self.project / ".session-relay/config.json").read_bytes()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            for _ in range(2):
                self.assertEqual(main(self.arguments(value)), 0)
        for line in output.getvalue().splitlines():
            self.assertEqual(json.loads(line)["status"], "claimed")
            self.assertFalse(json.loads(line)["hook_event_recorded"])
        for private in (str(self.workspace), "target-fixture", value["token"]):
            self.assertNotIn(private, output.getvalue())
        status = hooks.current_status(self.project)
        self.assertTrue(status["workspace_routes_to_project"])
        self.assertIsNone(status["counter"])
        self.assertEqual(status["observed_events"], [])
        self.assertEqual((self.project / ".session-relay/config.json").read_bytes(), before)

    def test_bad_original_pins_cannot_claim_or_write_binding(self):
        value = self.prepared()
        arguments = self.arguments(value)
        for flag, invalid in (("--handoff", str(self.workspace / "HANDOFF.md")),
                              ("--expected-digest", "0" * 64), ("--generation", "0" * 32)):
            changed = arguments.copy()
            changed[changed.index(flag) + 1] = invalid
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(changed), 1)
        self.assertEqual(lifecycle.public_status(self.project)["phase"], "awaiting-claim")
        self.assertEqual(list((self.workspace / ".session-relay").glob("binding-*.json")), [])

    def test_requires_host_identity_workspace_and_cooperative_state(self):
        value = self.prepared()
        with mock.patch.dict(os.environ, CODEX_THREAD_ID=""), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(self.arguments(value)), 1)
        with mock.patch.object(Path, "cwd", return_value=self.workspace.parent), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(self.arguments(value)), 1)
        with mock.patch.dict(os.environ, CODEX_THREAD_ID="source-fixture"), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(self.arguments(value)), 1)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(self.arguments(value)), 0)
        with mock.patch.dict(os.environ, CODEX_THREAD_ID="other-fixture"), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(self.arguments(value)), 1)

    def test_legacy_strict_state_is_preserved(self):
        value = self.prepared(cooperative=False)
        path = self.project / ".session-relay/transfer.json"
        before = path.read_bytes()
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(self.arguments(value)), 1)
        self.assertEqual(path.read_bytes(), before)

    def test_two_generations_send_and_resume_without_hook_events(self):
        actors = iter(("second-fixture", "third-fixture"))
        observed = []
        def sender(project, uri, opener):
            prompt = parse_qs(urlparse(uri).query)["prompt"][0]
            fingerprint = re.search(r"SHA256=([0-9a-f]{64})", prompt)[1]
            generation = re.search(r"；交接代际=([0-9a-f]{32})", prompt)[1]
            actor = next(actors)
            with mock.patch.dict(os.environ, CODEX_THREAD_ID=actor):
                result = production.resume_current(project, project / "HANDOFF.md", fingerprint, generation)
                self.assertEqual(result["status"], "claimed")
                self.assertEqual(hooks.current_status(project)["observed_events"], [])
            observed.append(actor)
            return {"status": "sent-observed"}
        with mock.patch.object(production.sys, "platform", "win32"), mock.patch.object(ui, "automatic_once", side_effect=sender):
            production.configure(self.project, auto_open=True, auto_send=True)
            for index, source in enumerate(("first-fixture", "second-fixture")):
                with mock.patch.dict(os.environ, CODEX_THREAD_ID=source):
                    lifecycle.write_handoff(self.project, self.text + str(index), source)
                    self.assertEqual(production.open_once(self.project, automatic=True)["status"], "sent-observed")
                    self.assertTrue(lifecycle.guard(self.project, source))
        self.assertEqual(observed, ["second-fixture", "third-fixture"])
        self.assertFalse(lifecycle.guard(self.project, "third-fixture"))
