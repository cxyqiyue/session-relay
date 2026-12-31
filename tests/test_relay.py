from concurrent.futures import ThreadPoolExecutor
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
from unittest import mock
import shlex
import subprocess
import sys
import tempfile
import unittest
import zipfile
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from session_relay import __version__, core, hooks, integrity, preflight, production
from session_relay.cli import main


def document(suffix=""):
    return "\n".join("## " + title + "\nVerified project fact " + str(i) + suffix + "\n"
                     for i, title in enumerate(core.SECTIONS))


class Project(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name).resolve()

    def write_handoff(self, suffix=""):
        (self.project / "HANDOFF.md").write_text(document(suffix), encoding="utf-8")


class HandoffTests(Project):
    def test_headings_order_empty_and_placeholder(self):
        self.assertEqual(core.validate(document()), document())
        invalid = ["", document().replace(core.SECTIONS[0], "wrong"), document() + "\n## Extra\ntext"]
        invalid += [document().replace("Verified project fact 0", x) for x in ("", "TODO", "待填写", "<describe>")]
        for text in invalid:
            with self.assertRaises(core.RelayError):
                core.validate(text)

    def test_secrets_never_echo_values(self):
        samples = ["sk-" + "A" * 30, "ghp_" + "b" * 30, "Bearer " + "x" * 30,
                   "https://name:" + "private" + "@example.invalid", "API_KEY=" + "private" * 4,
                   "C:" + "\\Users\\someone\\project", "/" + "home/someone/project"]
        for value in samples:
            with self.subTest(prefix=value[:5]), self.assertRaises(core.RelayError) as caught:
                core.validate(document() + "\n" + value)
            self.assertNotIn(value, str(caught.exception))

    def test_atomic_write_and_complete_prompt(self):
        draft = self.project / "draft.md"
        draft.write_text(document(), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--project", str(self.project), "write", "--input", str(draft)]), 0)
        self.assertEqual(core.handoff(self.project), document())
        self.assertIn(document(), core.resume_prompt(self.project))
        self.assertEqual(list(self.project.glob(".relay-*")), [])

    def test_oversized_and_invalid_encoding(self):
        for data in (b"a" * (core.MAX_TEXT + 1), b"\xff"):
            (self.project / "HANDOFF.md").write_bytes(data)
            with self.assertRaises(core.RelayError):
                core.handoff(self.project)

    def test_chinese_help_and_errors_keep_command_names(self):
        for command in ([], ["install"], ["configure"], ["desktop"]):
            output = io.StringIO()
            with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as result:
                main([*command, "--help"])
            self.assertEqual(result.exception.code, 0)
            self.assertIn("用法", output.getvalue())
            self.assertNotIn("show this help", output.getvalue())
            self.assertIn("--help", output.getvalue())
        error = io.StringIO()
        with contextlib.redirect_stderr(error):
            self.assertEqual(main(["--project", str(self.project), "validate"]), 1)
        self.assertIn("会话交接出错", error.getvalue())
        self.assertIn("文件", error.getvalue())

    def test_upstream_commands_are_removed(self):
        for command in ('start', 'doctor', 'inspect'):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(['--project', str(self.project), command])
        self.assertFalse((self.project / '.session-relay').exists())

    def test_symlink_rejected(self):
        source = self.project / "source.md"
        source.write_text(document(), encoding="utf-8")
        try:
            (self.project / "HANDOFF.md").symlink_to(source)
        except OSError:
            self.skipTest("Symlinks unavailable")
        with self.assertRaises(core.RelayError):
            core.handoff(self.project)


class HookTests(Project):
    def event(self, event="PostToolUse", **extra):
        return {"hook_event_name": event, "session_id": "one", "cwd": str(self.project), **extra}

    def state(self, session="one"):
        return json.loads((self.project / ".session-relay" / (core.digest(session) + ".json")).read_text())

    def test_threshold_dedup_and_single_stop(self):
        self.assertEqual(hooks.handle(self.event(tool_use_id="a"), 2), {})
        hooks.handle(self.event(tool_use_id="a"), 2)
        notice = hooks.handle(self.event("PostModelRequest", request_id="b"), 2)
        self.assertEqual(notice, {})  # PostModelRequest output is diagnostic-only.
        notice = hooks.handle(self.event(tool_use_id="next"), 2)
        self.assertIn("additionalContext", notice["hookSpecificOutput"])
        self.assertEqual(self.state()["steps"], 3)
        self.assertEqual(hooks.handle(self.event("Stop"), 2)["decision"], "block")
        self.assertEqual(hooks.handle(self.event("Stop"), 2), {})

    def test_stale_handoff(self):
        self.write_handoff()
        hooks.handle(self.event(), 1)
        self.assertEqual(hooks.handle(self.event("Stop"), 1)["decision"], "block")

    def test_model_failures_do_not_consume_retry_and_usage_is_per_request(self):
        def model(identifier, status, tokens):
            hooks.handle(self.event("PostModelRequest", request_id=identifier, status=status,
                                    token_usage={"input_tokens": tokens}))
        for status in ("failed", "cancelled", "unknown"):
            model("retry", status, 200000)
        self.assertEqual(self.state()["steps"], 0)
        model("retry", "completed", 100000)
        model("next", "completed", 100000)
        model("next", "completed", 200000)
        self.assertEqual(self.state()["steps"], 2)
        self.assertFalse(self.state()["due"])
        for identifier, tokens in enumerate((None, True, "180000", 179999)):
            model(identifier, "completed", tokens)
        self.assertFalse(self.state()["due"])
        model("large", "completed", 180000)
        self.assertTrue(self.state()["due"])
        with mock.patch.object(os, "environ", {"CODEX_THREAD_ID": "one"}):
            self.assertEqual(hooks.current_status(self.project)["trigger"], "input-tokens")
        self.assertIn("hookSpecificOutput", hooks.handle(self.event()))

    def test_model_request_generation_deduplicates_retries_but_not_the_whole_turn(self):
        event = self.event("PostModelRequest", request_id="generation-a", thread_id="one",
                           turn_id="shared-turn", model="fixture", kind="sampling", transcript_path=None,
                           status="failed", error="fixture", attempt_number=1, response_id=None, token_usage=None)
        hooks.handle(event)
        self.assertEqual(self.state()["steps"], 0)
        usage = {"input_tokens": 179999, "cached_input_tokens": 89000, "cache_write_input_tokens": 0,
                 "output_tokens": 200, "reasoning_output_tokens": 100, "total_tokens": 180199}
        completed = {**event, "model": "fallback", "status": "completed", "error": None,
                     "attempt_number": 2, "response_id": "response-a", "token_usage": usage}
        hooks.handle(completed)
        hooks.handle(completed)
        self.assertEqual(self.state()["steps"], 1)
        self.assertFalse(self.state()["due"])
        hooks.handle({**completed, "attempt_number": 1, "request_id": "generation-b", "response_id": None,
                      "token_usage": {**usage, "input_tokens": 180000, "total_tokens": 180200}})
        self.assertEqual(self.state()["steps"], 2)
        self.assertTrue(self.state()["due"])
        self.assertNotIn("generation-a", json.dumps(self.state()))

    def test_model_attempts_without_request_id_only_trigger_on_single_completed_input(self):
        def attempt(status, number, tokens=None):
            usage = None if tokens is None else {
                "input_tokens": tokens, "cached_input_tokens": tokens - 1, "output_tokens": 8000,
                "reasoning_output_tokens": 100, "total_tokens": tokens + 8000}
            event = self.event("PostModelRequest", status=status, attempt_number=number,
                               response_id=None, turn_id="same-turn", token_usage=usage)
            self.assertEqual(hooks.handle(event), {})

        attempt("failed", 1, 200000)
        attempt("cancelled", 2)
        attempt("completed", 3)
        attempt("completed", 1, 179999)
        attempt("completed", 1, 179999)
        self.assertEqual(self.state()["steps"], 3)
        self.assertFalse(self.state()["due"])
        attempt("completed", 1, 180000)
        self.assertEqual(self.state()["steps"], 4)
        self.assertTrue(self.state()["due"])
        self.assertEqual(self.state()["seen"], [])
        with mock.patch.object(os, "environ", {"CODEX_THREAD_ID": "one"}):
            current = hooks.current_status(self.project)
            self.assertEqual(current["observed_events"], ["PostModelRequest"])
            self.assertEqual(current["trigger"], "input-tokens")

    def test_diagnostic_write_failure_cannot_drop_stop_decision(self):
        with mock.patch.object(hooks, "_observation", side_effect=OSError("fixture")), contextlib.redirect_stderr(io.StringIO()):
            hooks.handle(self.event("PreCompact"))
            self.assertEqual(hooks.handle(self.event("Stop"))["decision"], "block")

    def test_fresh_handoff_and_stop_active(self):
        hooks.handle(self.event(), 1)
        self.write_handoff()
        self.assertEqual(hooks.handle(self.event("Stop"), 1), {})
        self.assertEqual(hooks.handle(self.event("Stop", stop_hook_active=True), 1), {})

    def test_precompact_session_isolation(self):
        self.assertEqual(hooks.handle(self.event("PreCompact")), {})
        self.assertIn("hookSpecificOutput", hooks.handle(self.event()))
        hooks.handle(self.event(session_id="two"))
        self.assertTrue(self.state()["due"])
        self.assertFalse(self.state("two")["due"])

    def test_concurrent_updates(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda i: hooks.handle(self.event(tool_use_id=str(i))), range(32)))
        self.assertEqual(self.state()["steps"], 32)

    def test_nested_cwd_uses_configured_root_and_respects_nested_git_boundary(self):
        production.configure(self.project, step_limit=1)
        child = self.project / "src/nested"
        child.mkdir(parents=True)
        self.assertEqual(hooks.hook_project(str(child)), self.project)
        self.assertIn("hookSpecificOutput", hooks.handle(self.event(cwd=str(child)), 1))
        self.assertFalse((child / ".session-relay").exists())
        nested_repo = self.project / "nested-repo"
        (nested_repo / ".git").mkdir(parents=True)
        self.assertEqual(hooks.hook_project(str(nested_repo)), nested_repo)

    def test_parent_workspace_prompt_binds_exact_project_across_future_events(self):
        first, second = self.project / "first", self.project / "second"
        for target in (first, second):
            target.mkdir()
            (target / "HANDOFF.md").write_text(document(target.name), encoding="utf-8")
            production.configure(target)
        prompt = parse_qs(urlparse(production.desktop_uri(first)).query)["prompt"][0]
        event = self.event("UserPromptSubmit", session_id="parent-new-session", prompt=prompt)
        self.assertEqual(hooks.handle(event), {})
        self.assertEqual(hooks.hook_project(str(self.project), "parent-new-session"), first)
        hooks.handle({**event, "hook_event_name": "PostToolUse"}, 1)
        state = first / ".session-relay" / (core.digest("parent-new-session") + ".json")
        self.assertTrue(json.loads(state.read_text())["due"])
        self.assertFalse((second / ".session-relay" / state.name).exists())
        other = parse_qs(urlparse(production.desktop_uri(second)).query)["prompt"][0]
        with self.assertRaises(core.RelayError):
            hooks.handle({**event, "prompt": other})

    def test_stale_or_unbound_prompt_cannot_bind_parent_workspace(self):
        target = self.project / "project"
        target.mkdir()
        (target / "HANDOFF.md").write_text(document(), encoding="utf-8")
        prompt = parse_qs(urlparse(production.desktop_uri(target)).query)["prompt"][0]
        event = self.event("UserPromptSubmit", session_id="refused", prompt=prompt)
        with self.assertRaises(core.RelayError):
            hooks.handle(event)
        production.configure(target)
        (target / "HANDOFF.md").write_text(document("changed"), encoding="utf-8")
        with self.assertRaises(core.RelayError):
            hooks.handle(event)
        self.assertFalse((self.project / ".session-relay" / ("binding-" + core.digest("refused") + ".json")).exists())

    def test_diagnostic_events_defer_notice_and_notice_is_sent_once(self):
        self.assertEqual(hooks.handle(self.event("PostModelRequest", request_id="model"), 1), {})
        self.assertEqual(hooks.handle(self.event("PreCompact"), 1), {})
        self.assertIn("additionalContext", hooks.handle(self.event(tool_use_id="tool"), 1)["hookSpecificOutput"])
        self.assertEqual(hooks.handle(self.event(tool_use_id="tool2"), 1), {})

    def test_malformed_hook_fails_open(self):
        result = subprocess.run([sys.executable, str(ROOT / "scripts/relay.py"), "hook"],
                                input="private-invalid-json", capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), {})
        self.assertNotIn("private-invalid-json", result.stderr)


class PublicationTests(Project):
    def git(self, *args):
        result = subprocess.run(["git", "-C", str(self.project), *args], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", errors="replace"))
        return result

    def init_git(self):
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")

    def test_deleted_handoff_still_blocks_history(self):
        self.init_git()
        (self.project / "HANDOFF.md").write_text(document(), encoding="utf-8")
        self.git("add", "HANDOFF.md")
        self.assertTrue(preflight.check(self.project))
        self.git("commit", "-qm", "fixture")
        self.git("rm", "HANDOFF.md")
        self.assertEqual(preflight.check(self.project), [])
        self.assertTrue(preflight.check(self.project, history=True))

    def test_secret_and_case_variant_blocked(self):
        self.init_git()
        (self.project / "safe.py").write_text("example = '" + "sk-" + "x" * 30 + "'\n", encoding="utf-8")
        self.git("add", "safe.py")
        self.assertTrue(any("provider-key" in x for x in preflight.check(self.project)))
        self.assertTrue(preflight.forbidden("nested/handoff.MD"))
        self.assertFalse(preflight.forbidden(".env.example"))

    def test_packages_clean_reproducible_and_runnable(self):
        spec = importlib.util.spec_from_file_location("package", ROOT / "scripts/package.py")
        package = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(package)
        original_info = zipfile.ZipInfo
        class OtherHostInfo(original_info):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.create_system = 3 if sys.platform == "win32" else 0
        for surface in ("portable", "codex-local"):
            path = package.build(surface, self.project)
            expected = path.read_bytes()
            with mock.patch.object(zipfile, "ZipInfo", OtherHostInfo), \
                    mock.patch.object(zipfile.zlib, "compressobj", side_effect=AssertionError("Compressor used")):
                self.assertEqual(expected, package.build(surface, self.project).read_bytes())
            with zipfile.ZipFile(path) as archive:
                self.assertFalse(any(preflight.forbidden(n) for n in archive.namelist()))
                self.assertEqual("hooks/hooks.json" in archive.namelist(), surface == "codex-local")
                manifest = json.loads(archive.read("plugin.json"))
                self.assertEqual(manifest["$schema"], "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json")
                self.assertEqual(manifest["name"], "session-relay")
                self.assertNotIn("schemaVersion", manifest)
                self.assertNotIn("id", manifest)
                self.assertNotIn("skills", manifest)
                native = json.loads(archive.read(".codex-plugin/plugin.json"))
                overlay = manifest["extensions"]["com.openai"]
                self.assertEqual(overlay, {k: native[k] for k in native if k in {"skills", "hooks", "interface"}})
                self.assertEqual(overlay["interface"]["displayName"], "会话交接")
                self.assertEqual(manifest["description"], native["description"])
                self.assertEqual(manifest["author"], {"name": "cxyqiyue"})
                self.assertEqual(overlay["interface"]["developerName"], "cxyqiyue")
                self.assertEqual(native["interface"]["developerName"], "cxyqiyue")
                for metadata in (manifest, native):
                    self.assertEqual(metadata["homepage"], "https://blog.qyfy.kdns.fr")
                    self.assertEqual(metadata["repository"], "https://github.com/cxyqiyue/session-relay")
                    self.assertNotIn("://", metadata["description"])
                interface = overlay["interface"]
                self.assertEqual(interface["category"], "Productivity")
                self.assertEqual(interface["websiteURL"], manifest["homepage"])
                body, _, link = interface["longDescription"].rpartition("\n\n")
                self.assertEqual(link, "[仓库 ↗](https://github.com/cxyqiyue/session-relay)")
                self.assertIn('authors = [{name = "cxyqiyue"}]', archive.read("pyproject.toml").decode())
                for text in (interface["displayName"], interface["shortDescription"], body):
                    self.assertRegex(text, "[一-龥]")
                    self.assertNotRegex(text, "[A-Za-z]")
                self.assertIn("自动发送一次", overlay["interface"]["longDescription"])
                for name in ("README.md", "docs/INSTALLATION.md", "docs/COMPATIBILITY.md", "skills/session-relay/SKILL.md"):
                    guide = archive.read(name).decode("utf-8")
                    self.assertIn("会话交接", guide)
                    self.assertNotIn("Never automate", guide)
                    self.assertNotIn("Session Relay", guide)
                    if name != "skills/session-relay/SKILL.md":
                        self.assertIn(__version__, guide)
                    if name in ("README.md", "docs/INSTALLATION.md"):
                        self.assertIn("cxyqiyue", guide)
                        self.assertIn("已安装", guide)
                self.assertEqual(overlay["skills"], "./skills/")
                self.assertEqual("hooks" in native, surface == "codex-local")
                if surface == "codex-local":
                    self.assertEqual(native["hooks"], "./hooks/hooks.json")
                    self.assertEqual(manifest["extensions"]["com.openai"]["hooks"], native["hooks"])
                else:
                    self.assertNotIn("hooks", overlay)
                extracted = self.project / surface
                archive.extractall(extracted)
            result = subprocess.run([sys.executable, str(extracted / "scripts/relay.py"), "--version"],
                                    cwd=extracted, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), __version__)
            self.assertEqual(integrity.verify(extracted)["version"], __version__)
            changed = extracted / "skills/session-relay/SKILL.md"
            changed.write_text("modified", encoding="utf-8")
            with self.assertRaises(core.RelayError):
                integrity.verify(extracted)
            if surface == "codex-local":
                config = json.loads((extracted / "hooks/hooks.json").read_text())
                command = config["hooks"]["PostToolUse"][0]["hooks"][0]["commandWindows" if sys.platform == "win32" else "command"]
                arguments = shlex.split(command)
                arguments[0] = sys.executable
                environment = os.environ.copy()
                environment["PLUGIN_ROOT"] = str(extracted)
                environment["CLAUDE_PLUGIN_ROOT"] = str(extracted)
                result = subprocess.run(arguments, env=environment, input="{}", capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), {})


class ProductionTests(Project):
    def test_configuration_is_explicit_and_versioned(self):
        self.assertFalse(production.config(self.project)["desktop_auto_open"])
        self.assertFalse((self.project / ".session-relay").exists())
        self.assertTrue(production.configure(self.project, True, 97)["desktop_auto_open"])
        self.assertEqual(production.config(self.project)["step_limit"], 97)
        for invalid in (0, 100001, True):
            with self.assertRaises(core.RelayError):
                production.configure(self.project, step_limit=invalid)

    def test_unknown_config_is_rejected(self):
        root = core.state_dir(self.project)
        for value in ({"schema": 2}, {**production.DEFAULT, "extra": True}, {**production.DEFAULT, "desktop_auto_open": "yes"}):
            core.save_json(root / "config.json", value)
            with self.assertRaises(core.RelayError):
                production.config(self.project)

    def test_invalid_direct_configuration_does_not_create_state(self):
        with self.assertRaises(core.RelayError):
            production.configure(self.project, auto_open="on")
        self.assertFalse((self.project / ".session-relay").exists())

    def test_desktop_url_encodes_path_without_handoff(self):
        root = self.project / "space & 中文"
        root.mkdir()
        (root / "HANDOFF.md").write_text(document(), encoding="utf-8")
        uri = production.desktop_uri(root)
        parsed = urlparse(uri)
        self.assertEqual(parsed.scheme, "codex")
        self.assertEqual(parsed.netloc, "threads")
        self.assertEqual(parsed.path, "/new")
        self.assertEqual(parse_qs(parsed.query)["path"], [root.parent.as_posix()])
        self.assertIn("HANDOFF.md", parse_qs(parsed.query)["prompt"][0])
        self.assertLessEqual(len(uri), 2048)
        if os.name == "nt":
            self.assertNotIn("\\", parse_qs(parsed.query)["prompt"][0])
        self.assertNotIn("Verified project fact", uri)

    def test_resume_pins_one_project_path_and_digest_among_sibling_handoffs(self):
        first, second = self.project / "first", self.project / "second"
        first.mkdir()
        second.mkdir()
        (first / "HANDOFF.md").write_text(document("first"), encoding="utf-8")
        (second / "HANDOFF.md").write_text(document("second"), encoding="utf-8")
        expected = core.digest(core.handoff(first))
        query = parse_qs(urlparse(production.desktop_uri(first)).query)
        self.assertEqual(query["path"], [first.parent.as_posix()])
        self.assertIn(expected, query["prompt"][0])
        self.assertIn(json.dumps((first / "HANDOFF.md").as_posix(), ensure_ascii=False), query["prompt"][0])
        self.assertNotIn(str(second), query["prompt"][0])
        self.assertNotIn(core.digest(core.handoff(second)), query["prompt"][0])
        (first / "HANDOFF.md").write_text(document("replaced"), encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--project", str(first), "validate", "--expected-digest", expected]), 1)
        self.assertFalse((first / ".session-relay").exists())

    def test_parent_workspace_preserves_exact_project_and_round_trips_in_local_process(self):
        first = self.project / "space & 中文 # %"
        sibling = self.project / "sibling"
        first.mkdir()
        sibling.mkdir()
        (first / "HANDOFF.md").write_text(document("first"), encoding="utf-8")
        (sibling / "HANDOFF.md").write_text(document("other"), encoding="utf-8")
        production.configure(first, desktop_workspace=self.project, auto_open=True)
        event = {"hook_event_name": "PostToolUse", "session_id": "workspace", "cwd": str(first)}
        hooks.handle(event, 1)
        (first / "HANDOFF.md").write_text(document("fresh"), encoding="utf-8")
        with mock.patch.object(production, "dispatch") as dispatch:
            self.assertIs(hooks.handle({**event, "hook_event_name": "Stop"}, 1)["continue"], False)
        dispatch.assert_not_called()
        query = parse_qs(urlparse(production.desktop_uri(first)).query)
        self.assertEqual(query["path"], [self.project.as_posix()])
        prompt = query["prompt"][0]
        target = first / "HANDOFF.md"
        self.assertIn(json.dumps(target.as_posix(), ensure_ascii=False), prompt)
        self.assertNotIn(sibling.as_posix(), prompt)
        self.assertIn("workdir报267", prompt)
        script = ("from pathlib import Path; import hashlib,sys; "
                  "text=Path(sys.argv[1]).read_bytes().decode('utf-8-sig').replace('\\r\\n','\\n'); "
                  "print(hashlib.sha256(text.encode('utf-8')).hexdigest())")
        result = subprocess.run([sys.executable, "-c", script, target.as_posix()],
                                cwd=query["path"][0], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), core.digest(core.handoff(first)))

    def test_workspace_configuration_cli_redacts_paths_and_preserves_other_settings(self):
        production.configure(self.project, auto_open=True, step_limit=97)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["--project", str(self.project), "configure",
                                   "--desktop-workspace", str(self.project.parent)]), 0)
        result = json.loads(output.getvalue())
        self.assertTrue(result["desktop_workspace_configured"])
        self.assertNotIn("desktop_workspace", result)
        settings = production.config(self.project)
        self.assertEqual(settings["desktop_workspace"], self.project.parent.as_posix())
        self.assertTrue(settings["desktop_auto_open"])
        self.assertEqual(settings["step_limit"], 97)

    def test_schema_two_migration_keeps_project_opt_in_without_guessing_workspace(self):
        core.save_json(core.state_dir(self.project) / "config.json",
                       {"schema": 2, "step_limit": 97, "desktop_auto_open": True, "project_bound": True})
        settings = production.config(self.project)
        self.assertEqual(settings["schema"], 3)
        self.assertTrue(settings["project_bound"])
        self.assertTrue(settings["desktop_auto_open"])
        self.assertIsNone(settings["desktop_workspace"])
        self.write_handoff()
        query = parse_qs(urlparse(production.desktop_uri(self.project)).query)
        self.assertEqual(query["path"], [self.project.parent.as_posix()])

    def test_invalid_workspace_is_refused_without_writing_configuration(self):
        child = self.project / "child"
        child.mkdir()
        with tempfile.TemporaryDirectory() as outside:
            for target in (child, Path(outside), self.project / "missing"):
                with self.subTest(target=target), self.assertRaises(core.RelayError):
                    production.configure(self.project, desktop_workspace=target)
        self.assertFalse((self.project / ".session-relay").exists())

    def test_stored_unavailable_workspace_does_not_dispatch_or_write_receipt(self):
        self.write_handoff()
        settings = production.configure(self.project)
        settings["desktop_workspace"] = (self.project / "missing").as_posix()
        core.save_json(self.project / ".session-relay/config.json", settings)
        with mock.patch.object(production, "dispatch") as dispatch:
            with self.assertRaises(core.RelayError):
                production.open_once(self.project)
            dispatch.assert_not_called()
        self.assertEqual(list((self.project / ".session-relay").glob("desktop-*.json")), [])

    def test_normalized_bom_crlf_digest_is_used_in_pinned_prompt_and_validation(self):
        (self.project / "HANDOFF.md").write_bytes(b"\xef\xbb\xbf" + document().replace("\n", "\r\n").encode("utf-8"))
        expected = core.digest(document())
        query = parse_qs(urlparse(production.desktop_uri(self.project)).query)
        self.assertIn(expected, query["prompt"][0])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--project", str(self.project), "validate", "--expected-digest", expected]), 0)

    def test_overlong_encoded_uri_is_refused_before_creating_receipt(self):
        target = self.project / ("中" * 70)
        target.mkdir()
        (target / "HANDOFF.md").write_text(document(), encoding="utf-8")
        with self.assertRaises(core.RelayError):
            production.open_once(target, opener=mock.Mock())
        self.assertFalse((target / ".session-relay").exists())

    def test_legacy_workspace_settings_cannot_implicitly_enable_project_handoff(self):
        (self.project / ".git").mkdir()
        root = core.state_dir(self.project)
        core.save_json(root / "config.json", {"schema": 1, "step_limit": 1, "desktop_auto_open": True})
        self.assertFalse(production.config(self.project)["project_bound"])
        event = {"hook_event_name": "PostToolUse", "session_id": "unbound", "cwd": str(self.project)}
        hooks.handle(event, 1)
        self.write_handoff()
        with mock.patch.object(production, "dispatch") as dispatch:
            hooks.handle({**event, "hook_event_name": "Stop"}, 1)
            dispatch.assert_not_called()
            production.configure(self.project, auto_open=True)
            self.assertIs(hooks.handle({**event, "hook_event_name": "Stop"}, 1)["continue"], False)
            dispatch.assert_not_called()
            self.assertEqual(production.status(self.project)["transfer"]["phase"], "waiting-source-end")

    def test_desktop_thread_ids_cannot_inject_routes(self):
        identifier = "00000000-0000-4000-8000-000000000001"
        self.assertEqual(production.desktop_uri(self.project, identifier), "codex://threads/" + identifier)
        for value in ("../../x", "anything?prompt=unsafe", "", "0000\n"):
            with self.assertRaises(core.RelayError):
                production.desktop_uri(self.project, value)

    def test_concurrent_open_is_dispatched_once(self):
        self.write_handoff()
        calls = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: production.open_once(self.project, opener=calls.append), range(8)))
        self.assertEqual(len(calls), 1)
        self.assertEqual(sum(r["status"] == "dispatched" for r in results), 1)

    def test_failed_dispatch_is_not_automatically_retried(self):
        self.write_handoff()
        with self.assertRaises(core.RelayError):
            production.open_once(self.project, opener=mock.Mock(side_effect=core.RelayError("unavailable")))
        calls = []
        self.assertEqual(production.open_once(self.project, opener=calls.append)["status"], "already-dispatched-or-uncertain")
        self.assertEqual(calls, [])

    def test_thread_uuid_variants_share_one_receipt_and_invalid_ids_leave_none(self):
        self.write_handoff()
        with self.assertRaises(core.RelayError):
            production.open_once(self.project, "../invalid", opener=lambda _: None)
        self.assertFalse((self.project / ".session-relay").exists())
        calls = []
        identifier = "aaaaaaaa-0000-4000-8000-000000000001"
        production.open_once(self.project, identifier, opener=calls.append)
        production.open_once(self.project, identifier.upper(), opener=calls.append)
        self.assertEqual(len(calls), 1)

    def test_opted_in_hook_retires_only_after_fresh_handoff_without_opening(self):
        production.configure(self.project, auto_open=True)
        event = {"hook_event_name": "PostToolUse", "session_id": "desktop-test", "cwd": str(self.project)}
        hooks.handle(event, 1)
        with mock.patch.object(production, "dispatch") as dispatch:
            hooks.handle({**event, "hook_event_name": "Stop"}, 1)
            dispatch.assert_not_called()
            self.write_handoff()
            self.assertIs(hooks.handle({**event, "hook_event_name": "Stop", "stop_hook_active": True}, 1)["continue"], False)
            self.assertIs(hooks.handle({**event, "hook_event_name": "Stop"}, 1)["continue"], False)
            dispatch.assert_not_called()

    def test_status_does_not_echo_content_or_paths(self):
        self.write_handoff()
        production.configure(self.project, desktop_workspace=self.project.parent)
        receipt = production.open_once(self.project, opener=lambda _: None)
        self.assertTrue(receipt["manual_send_required"])
        self.assertFalse(receipt["settings_clone_supported"])
        serialized = json.dumps(production.status(self.project))
        self.assertNotIn(str(self.project), serialized)
        self.assertNotIn(self.project.parent.as_posix(), serialized)
        self.assertNotIn("Verified project fact", serialized)
        self.assertIn('"handoff_valid": true', serialized)
        self.assertEqual(production.status(self.project)["desktop_capabilities"]["automatic_send"], sys.platform == "win32")
        self.assertEqual(production.status(self.project)["desktop_capabilities"]["automatic_send_requires"],
                         "windows-codex-visible-ui-and-project-opt-in")
        self.assertFalse(production.status(self.project)["desktop_capabilities"]["session_settings_clone"])

    def test_status_refuses_secret_diagnostic_fields(self):
        root = core.state_dir(self.project)
        core.save_json(root / "receipt-example.json", {"thread_id": "sk-" + "x" * 30})
        with self.assertRaises(core.RelayError):
            production.status(self.project)

    def test_corrupted_hook_state_is_refused(self):
        root = core.state_dir(self.project)
        core.save_json(root / (core.digest("bad") + ".json"), {"steps": True, "seen": [], "due": False, "prompted": False})
        with self.assertRaises(core.RelayError):
            hooks.handle({"hook_event_name": "Stop", "session_id": "bad", "cwd": str(self.project)})

    def test_strict_hook_state_and_event_types(self):
        root = core.state_dir(self.project)
        event = {"hook_event_name": "Stop", "session_id": "strict", "cwd": str(self.project)}
        valid = {"schema": 1, "steps": 0, "seen": [], "due": False, "prompted": False}
        for override in ({"schema": True}, {"due_digest": []}, {"extra": "private"}, {"seen": ["x" * 64]}):
            core.save_json(root / (core.digest("strict") + ".json"), {**valid, **override})
            with self.subTest(override=override), self.assertRaises(core.RelayError):
                hooks.handle(event)
        with self.assertRaises(core.RelayError):
            hooks.handle({**event, "stop_hook_active": "false"})
        with self.assertRaises(core.RelayError):
            hooks.handle(event, True)

    @unittest.skipUnless(sys.platform == "win32", "Windows-specific junction boundary")
    def test_windows_reparse_point_is_rejected(self):
        from types import SimpleNamespace
        path = self.project / ".session-relay"
        with mock.patch.object(Path, "lstat", return_value=SimpleNamespace(st_mode=0o040755, st_file_attributes=0x400)):
            with self.assertRaises(core.RelayError):
                production.directory(self.project)


if __name__ == "__main__":
    unittest.main()
