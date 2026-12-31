from concurrent.futures import ThreadPoolExecutor
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from session_relay import __version__, core, hooks, lifecycle, production
from session_relay.cli import main


class CurrentBindingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve()
        self.project = self.workspace / "中文 & project"
        self.project.mkdir()
        production.configure(self.project, desktop_workspace=self.workspace, step_limit=97)
        # Keep native Windows environment entries with empty values intact.
        self.host = mock.patch.object(production.os, "environ", {**os.environ, "CODEX_THREAD_ID": "host-supplied-fixture"})
        self.host.start()
        self.addCleanup(self.host.stop)
        cwd = mock.patch.object(Path, "cwd", return_value=self.workspace)
        cwd.start()
        self.addCleanup(cwd.stop)

    def binding(self):
        return self.workspace / ".session-relay" / ("binding-" + core.digest("host-supplied-fixture") + ".json")

    def event(self, cwd, name="PostToolUse", *, limit=4, **extra):
        return hooks.handle({"hook_event_name": name, "cwd": str(cwd),
                             "session_id": "host-supplied-fixture", **extra}, limit)

    def counter(self, root):
        return root / ".session-relay" / (core.digest("host-supplied-fixture") + ".json")

    def resume_document(self, project):
        document = "\n".join("## " + title + "\nPrivate fixture content." for title in core.SECTIONS)
        (project / "HANDOFF.md").write_bytes(document.replace("\n", "\r\n").encode("utf-8-sig"))
        return document

    def test_resume_from_workspace_binds_first_prompt_and_normalized_digest(self):
        document = self.resume_document(self.project)
        other = self.workspace / "other"
        other.mkdir()
        production.configure(other)
        (other / "HANDOFF.md").write_text("invalid sibling", encoding="utf-8")
        config = self.project / ".session-relay/config.json"
        before = config.read_bytes()
        for prompt in ("阅读 中文 & project/HANDOFF.md 继续执行", "`阅读 中文 & project/HANDOFF.md 继续执行`  ，附加问题？"):
            result = self.event(self.workspace, "UserPromptSubmit", prompt=prompt)
            output = result["hookSpecificOutput"]
            self.assertEqual(output["hookEventName"], "UserPromptSubmit")
            self.assertIn(core.digest(document), output["additionalContext"])
            for private in ("Private fixture", "中文", "附加问题", self.workspace.as_posix(), "host-supplied-fixture"):
                self.assertNotIn(private, json.dumps(result, ensure_ascii=False))
        self.assertTrue(hooks.current_status(self.project)["workspace_routes_to_project"])
        self.assertIsNone(hooks.current_status(self.project)["counter"])
        self.assertEqual(self.event(self.workspace, "PostModelRequest", request_id="first"), {})
        self.assertEqual(hooks.current_status(self.project)["effective_steps"], 1)
        self.assertEqual(hooks.current_status(self.project)["observed_events"], ["PostModelRequest", "UserPromptSubmit"])
        self.assertFalse(self.counter(self.workspace).exists())
        self.assertFalse(self.counter(other).exists())
        self.assertEqual(config.read_bytes(), before)

    def test_resume_only_recognizes_one_explicit_local_path(self):
        prompt = "阅读 中文 & project/HANDOFF.md 继续执行"
        cases = [None, 1, "", "阅读 HANDOFF.md 继续执行", "示例：" + prompt, "`" + prompt,
                 "`" + prompt + "` 改为其他项目", prompt + "，其他内容", "```" + prompt + "```"]
        cases.extend("`" + prompt + "`，" + tail for tail in
                     ("另一个/HANDOFF.md", "SHA256=abc", "交接凭证=fixture", "目标项目=other", "继续执行"))
        cases.extend("阅读 " + name + "/HANDOFF.md 继续执行" for name in
                     (".", "..", "a/../b", "a//b", "C:/folder", "//share", "/tmp", "a\\b", "a ", "a.",
                      "foo:abc", "a\nb", "a\x00b", "x" * 1025))
        for case in cases:
            with self.subTest(case=case):
                self.assertIsNone(hooks._resume_path(case))
        self.assertFalse(self.binding().exists())

    def test_resume_requires_configured_workspace_and_valid_handoff(self):
        nested = self.project / "nested"
        nested.mkdir()
        prompt = "阅读 中文 & project/nested/HANDOFF.md 继续执行"
        def submit():
            return self.event(self.workspace, "UserPromptSubmit", prompt=prompt)
        self.assertEqual(submit(), {})
        self.assertFalse((nested / ".session-relay").exists())
        self.resume_document(nested)
        production.configure(nested, desktop_workspace=self.project)
        self.assertEqual(submit()["decision"], "block")
        production.configure(nested, desktop_workspace=self.workspace)
        path = nested / "HANDOFF.md"
        path.unlink()
        self.assertEqual(submit()["decision"], "block")
        path.write_text("private broken document", encoding="utf-8")
        failure = submit()
        self.assertEqual(failure["decision"], "block")
        self.assertNotIn("private", str(failure))
        self.assertFalse(self.binding().exists())
        self.resume_document(nested)
        self.assertIn("hookSpecificOutput", submit())
        self.assertTrue(hooks.current_status(nested)["workspace_routes_to_project"])

    def test_resume_rejects_linked_ancestors_before_reading_the_project(self):
        self.resume_document(self.project)
        link = self.workspace / "alias"
        try:
            link.symlink_to(self.project, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        with mock.patch.object(hooks, "current_digest") as fingerprint, self.assertRaises(core.RelayError):
            self.event(self.workspace, "UserPromptSubmit", prompt="阅读 alias/HANDOFF.md 继续执行")
        fingerprint.assert_not_called()
        self.assertFalse(self.binding().exists())

    def test_resume_rejects_conflicting_binding_and_preserves_first_target(self):
        self.resume_document(self.project)
        other = self.workspace / "other"
        other.mkdir()
        production.configure(other)
        production.bind_current(other)
        before = self.binding().read_bytes()
        with self.assertRaises(core.RelayError):
            self.event(self.workspace, "UserPromptSubmit", prompt="阅读 中文 & project/HANDOFF.md 继续执行")
        self.assertEqual(self.binding().read_bytes(), before)

    def test_resume_cannot_claim_transfer_or_read_retired_project(self):
        self.resume_document(self.project)
        lifecycle.prepare(self.project, "source")
        for session in ("source", "host-supplied-fixture"):
            with mock.patch.object(hooks, "current_digest") as fingerprint:
                result = self.event(self.workspace, "UserPromptSubmit", session_id=session,
                                    prompt="阅读 中文 & project/HANDOFF.md 继续执行")
                self.assertEqual(result["decision"], "block")
                fingerprint.assert_not_called()
        self.assertEqual(lifecycle.public_status(self.project)["phase"], "waiting-source-end")
        self.assertFalse(self.binding().exists())

    def test_resume_respects_workspace_fence_even_when_already_routed(self):
        self.resume_document(self.project)
        self.resume_document(self.workspace)
        production.bind_current(self.project)
        lifecycle.prepare(self.workspace, "source")
        with mock.patch.object(hooks, "current_digest") as fingerprint:
            result = self.event(self.workspace, "UserPromptSubmit", prompt="阅读 中文 & project/HANDOFF.md 继续执行")
            self.assertEqual(result["decision"], "block")
            fingerprint.assert_not_called()

    def test_bound_threshold_counts_both_roots_without_moving_or_rewriting_parent(self):
        self.event(self.workspace, tool_use_id="w1")
        self.event(self.workspace, "PostModelRequest", request_id="w2")
        self.event(self.project, tool_use_id="p1")
        previous = self.counter(self.workspace).read_bytes()
        unbound = hooks.current_status(self.project)
        self.assertEqual((unbound["effective_steps"], unbound["workspace_contribution"]), (1, 0))
        production.bind_current(self.project)
        production.bind_current(self.project)
        self.assertEqual(hooks.current_status(self.project)["effective_steps"], 3)
        result = self.event(self.workspace, tool_use_id="p2")
        self.assertIn("HANDOFF.md", result["hookSpecificOutput"]["additionalContext"])
        status = hooks.current_status(self.project)
        self.assertEqual(status["counter"], {"steps": 2, "due": True, "prompted": False})
        self.assertEqual((status["effective_steps"], status["workspace_contribution"]), (4, 2))
        self.assertEqual(status["trigger"], "step-limit")
        self.assertEqual(status["observed_events"], ["PostToolUse"])
        self.assertEqual(self.event(self.project, tool_use_id="p3"), {})
        self.assertEqual(self.event(self.workspace, "Stop")["decision"], "block")
        self.assertEqual(self.event(self.workspace, "Stop"), {})
        self.assertEqual(self.counter(self.workspace).read_bytes(), previous)

    def test_replayed_ids_are_deduplicated_before_and_after_binding(self):
        for root in (self.workspace, self.project):
            self.event(root, tool_use_id="shared")
        self.event(self.workspace, "PostModelRequest", request_id="shared")
        production.bind_current(self.project)
        for _ in range(2):
            self.assertEqual(self.event(self.project, tool_use_id="shared"), {})
            self.assertEqual(self.event(self.workspace, "PostModelRequest", request_id="shared"), {})
        status = hooks.current_status(self.project)
        self.assertEqual(status["counter"]["steps"], 1)
        self.assertEqual((status["effective_steps"], status["workspace_contribution"]), (2, 1))
        self.assertEqual(self.event(self.workspace), {})  # No ID, count each delivery.
        self.assertIn("hookSpecificOutput", self.event(self.project))
        self.assertEqual(hooks.current_status(self.project)["effective_steps"], 4)

    def test_bound_prompt_retains_only_steps_and_uses_project_handoff(self):
        document = "\n".join("## " + title + "\nLocal fixture." for title in core.SECTIONS)
        (self.project / "HANDOFF.md").write_text(document, encoding="utf-8")
        self.event(self.workspace, "PreCompact")
        self.event(self.workspace, tool_use_id="w1")
        prompt = parse_qs(urlparse(production.desktop_uri(self.project)).query)["prompt"][0]
        self.event(self.workspace, "UserPromptSubmit", prompt=prompt)
        before = {f: f.read_bytes() for root in (self.project, self.workspace)
                  for f in (root / ".session-relay").iterdir()}
        status = hooks.current_status(self.project)
        self.assertIsNone(status["counter"])
        self.assertIsNone(status["trigger"])
        self.assertEqual(status["effective_steps"], 1)
        self.assertEqual(before, {f: f.read_bytes() for root in (self.project, self.workspace)
                                  for f in (root / ".session-relay").iterdir()})
        self.assertEqual(self.event(self.workspace, tool_use_id="p1", limit=3), {})
        self.assertIn("hookSpecificOutput", self.event(self.project, tool_use_id="p2", limit=3))
        state = core.load_json(self.counter(self.project), {})
        self.assertEqual(state["due_digest"], core.digest(document))
        self.assertEqual(hooks.current_status(self.project)["trigger"], "step-limit")
        (self.project / "HANDOFF.md").write_text(document + " Updated.", encoding="utf-8")
        self.assertEqual(self.event(self.workspace, "Stop", limit=3), {})

    def test_workspace_history_requires_exact_project_and_identity_and_distinct_roots(self):
        self.event(self.workspace, tool_use_id="w1")
        production.bind_current(self.project)
        sibling = self.workspace / "other-project"
        sibling.mkdir()
        production.configure(sibling, desktop_workspace=self.workspace)
        self.assertEqual(self.event(sibling, limit=2), {})
        self.assertEqual(hooks.current_status(sibling)["effective_steps"], 1)
        with mock.patch.dict(os.environ, CODEX_THREAD_ID="other-session"):
            production.bind_current(self.project)
            self.assertEqual(hooks.current_status(self.project)["effective_steps"], 0)
        production.configure(self.project, desktop_workspace=self.project)
        with mock.patch.object(Path, "cwd", return_value=self.project):
            production.bind_current(self.project)
        self.assertEqual(self.event(self.project, limit=2), {})
        self.assertEqual(hooks.current_status(self.project)["workspace_contribution"], 0)
        self.assertIn("hookSpecificOutput", self.event(self.project, limit=2))

    def test_corrupt_workspace_history_does_not_break_project_or_disclose_content(self):
        production.bind_current(self.project)
        parent = self.counter(self.workspace)
        for invalid in ({"steps": True}, {"steps": 0, "seen": [core.digest("impossible")]},
                        {"steps": 99, "seen": ["private content"]}):
            core.save_json(parent, {"due": True, "prompted": True, "seen": [], **invalid})
            status = hooks.current_status(self.project)
            self.assertIsNone(status["workspace_contribution"])
            self.assertEqual(status["effective_steps"], 0)
            self.assertNotIn("private content", json.dumps(status))
        old = parent.read_bytes()
        self.assertEqual(self.event(self.workspace, limit=2), {})
        self.assertIn("hookSpecificOutput", self.event(self.workspace, limit=2))
        self.assertEqual(self.event(self.workspace, "Stop", limit=2)["decision"], "block")
        self.assertEqual(parent.read_bytes(), old)

    def test_command_uses_one_route_for_config_and_counter_and_respects_override(self):
        production.configure(self.project, step_limit=2)
        production.bind_current(self.project)
        payload = {"hook_event_name": "PostToolUse", "session_id": "host-supplied-fixture",
                   "cwd": str(self.workspace), "tool_use_id": "first"}
        os.environ.pop("SESSION_RELAY_STEP_LIMIT", None)
        for index, override in enumerate((None, "3", None)):
            if override is not None:
                os.environ["SESSION_RELAY_STEP_LIMIT"] = override
            else:
                os.environ.pop("SESSION_RELAY_STEP_LIMIT", None)
            data = json.dumps({**payload, "tool_use_id": str(index)})
            with mock.patch.object(hooks, "hook_project", wraps=hooks.hook_project) as route, \
                    mock.patch.object(sys, "stdin", io.StringIO(data)), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(hooks.run(), 0)
                route.assert_called_once_with(str(self.workspace), payload["session_id"])
                self.assertEqual("hookSpecificOutput" in json.loads(out.getvalue()), index == 2)

    def test_concurrent_completion_after_binding_issues_one_notice(self):
        self.event(self.workspace, tool_use_id="prior")
        production.bind_current(self.project)
        def complete(i):
            return self.event(self.workspace if i % 2 else self.project, tool_use_id=str(i % 6), limit=7)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(complete, range(12)))
        self.assertEqual(sum("hookSpecificOutput" in r for r in results), 1)
        status = hooks.current_status(self.project)
        self.assertEqual((status["effective_steps"], status["counter"]["steps"]), (7, 6))

    def test_explicit_binding_routes_future_events_without_creating_synthetic_events(self):
        original = (self.project / ".session-relay/config.json").read_bytes()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["--project", str(self.project), "configure", "--bind-current"]), 0)
        public = output.getvalue()
        self.assertTrue(json.loads(public)["current_session_bound"])
        for private in (self.workspace.as_posix(), "host-supplied-fixture", core.digest("host-supplied-fixture")):
            self.assertNotIn(private, public)
        self.assertEqual(json.loads(self.binding().read_text(encoding="utf-8")),
                         {"schema": 1, "project": self.project.as_posix()})
        self.assertFalse((self.project / ".session-relay" / (core.digest("host-supplied-fixture") + ".json")).exists())
        self.assertEqual((self.project / ".session-relay/config.json").read_bytes(), original)
        self.assertEqual(hooks.hook_project(str(self.workspace), "host-supplied-fixture"), self.project)
        hooks.handle({"hook_event_name": "PostToolUse", "cwd": str(self.workspace),
                      "session_id": "host-supplied-fixture", "tool_use_id": "after-binding"})
        state = self.project / ".session-relay" / (core.digest("host-supplied-fixture") + ".json")
        self.assertEqual(json.loads(state.read_text())["steps"], 1)
        self.assertFalse((self.workspace / ".session-relay" / state.name).exists())

    def test_missing_or_invalid_host_identity_does_not_bind(self):
        for identity in ("", "x" * 4097, None):
            with self.subTest(identity_length=len(identity or "")), mock.patch.dict(os.environ):
                os.environ.pop("CODEX_THREAD_ID", None)
                if identity is not None:
                    os.environ["CODEX_THREAD_ID"] = identity
                with self.assertRaises(core.RelayError):
                    production.bind_current(self.project)
        self.assertFalse(self.binding().exists())

    def test_current_status_reads_only_bound_identity_and_does_not_create_files(self):
        production.bind_current(self.project)
        root = self.project / ".session-relay"
        before = {p.name: p.read_bytes() for p in root.iterdir()}
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["--project", str(self.project), "status", "--current"]), 0)
        status = json.loads(output.getvalue())
        self.assertIsNone(status["counter"])
        self.assertTrue(status["workspace_routes_to_project"])
        self.assertEqual(status["observed_events"], [])
        self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})
        event = {"session_id": "host-supplied-fixture", "cwd": str(self.workspace),
                 "hook_event_name": "PostToolUse", "tool_input": "private content"}
        hooks.handle(event, limit=1)
        hooks.handle({**event, "hook_event_name": "PreToolUse"})
        current = hooks.current_status(self.project)
        self.assertEqual(current["version"], __version__)
        self.assertEqual(current["observed_events"], ["PostToolUse", "PreToolUse"])
        self.assertEqual(current["trigger"], "step-limit")
        self.assertEqual(current["counter"]["steps"], 1)
        for private in (self.workspace.as_posix(), "private content", event["session_id"], core.digest(event["session_id"])):
            self.assertNotIn(private, json.dumps(current, ensure_ascii=False))
        with mock.patch.object(os, "environ", {"CODEX_THREAD_ID": "another"}):
            self.assertIsNone(hooks.current_status(self.project)["counter"])
            self.assertEqual(hooks.current_status(self.project)["observed_events"], [])
        with mock.patch.object(os, "environ", {}):
            self.assertFalse(hooks.current_status(self.project)["host_identity_present"])

    def test_prior_counter_is_not_evidence_of_current_version_events(self):
        root = self.project / ".session-relay"
        key = core.digest("host-supplied-fixture")
        core.save_json(root / (key + ".json"), {"steps": 27, "due": True, "prompted": False, "seen": []})
        core.save_json(root / ("observed-0.1.0-" + key + ".json"), {"events": ["Stop"], "trigger": "pre-compact"})
        current = hooks.current_status(self.project)
        self.assertEqual(current["counter"]["steps"], 27)
        self.assertIsNone(current["trigger"])
        self.assertEqual(current["observed_events"], [])

    def test_unbound_project_or_wrong_cwd_cannot_bind(self):
        target = self.workspace / "unconfigured"
        target.mkdir()
        with self.assertRaises(core.RelayError):
            production.bind_current(target)
        self.assertFalse((target / ".session-relay").exists())
        with mock.patch.object(Path, "cwd", return_value=target), self.assertRaises(core.RelayError):
            production.bind_current(self.project)
        self.assertFalse(self.binding().exists())

    def test_repeated_and_concurrent_binding_is_idempotent_but_cannot_rebind(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda _: production.bind_current(self.project), range(8)))
        previous = self.binding().read_bytes()
        sibling = self.workspace / "sibling"
        sibling.mkdir()
        production.configure(sibling, desktop_workspace=self.workspace)
        with self.assertRaises(core.RelayError):
            production.bind_current(sibling)
        self.assertEqual(self.binding().read_bytes(), previous)

    def test_corrupt_or_boolean_schema_binding_is_preserved_and_refused(self):
        path = self.binding()
        path.parent.mkdir(exist_ok=True)
        for content in ("invalid", "[]", json.dumps({"schema": True, "project": self.project.as_posix()})):
            path.write_text(content, encoding="utf-8")
            with self.assertRaises(core.RelayError):
                production.bind_current(self.project)
            self.assertEqual(path.read_text(encoding="utf-8"), content)

    def test_invalid_stored_workspace_and_combined_cli_flags_do_not_modify_config(self):
        path = self.project / ".session-relay/config.json"
        original = path.read_bytes()
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--project", str(self.project), "configure", "--bind-current", "--step-limit", "1"]), 1)
        self.assertEqual(path.read_bytes(), original)
        value = production.config(self.project)
        value["desktop_workspace"] = (self.workspace / "missing").as_posix()
        core.save_json(path, value)
        before = path.read_bytes()
        with self.assertRaises(core.RelayError):
            production.bind_current(self.project)
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse(self.binding().exists())

    def test_pending_transfer_cannot_be_bypassed_with_current_binding(self):
        document = "\n".join("## " + title + "\nVerified fixture.\n" for title in core.SECTIONS)
        (self.project / "HANDOFF.md").write_text(document, encoding="utf-8")
        lifecycle.prepare(self.project, "old-source-fixture")
        with self.assertRaises(core.RelayError):
            production.bind_current(self.project)
        self.assertFalse(self.binding().exists())
        self.assertEqual(lifecycle.public_status(self.project)["phase"], "waiting-source-end")

    def test_retired_source_cannot_bind(self):
        core.save_json(self.project / ".session-relay" / ("retired-" + core.digest("host-supplied-fixture") + ".json"),
                       {"schema": 1, "token": "fixture"})
        with self.assertRaises(core.RelayError):
            production.bind_current(self.project)
        self.assertFalse(self.binding().exists())
