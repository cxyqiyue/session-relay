from concurrent.futures import ThreadPoolExecutor
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from session_relay import appserver, core, hooks, preflight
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

    def test_explicit_send_required(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--project", str(self.project), "start"]), 1)
        self.assertFalse((self.project / ".session-relay").exists())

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
        self.assertIn("additionalContext", notice["hookSpecificOutput"])
        self.assertEqual(self.state()["steps"], 2)
        self.assertEqual(hooks.handle(self.event("Stop"), 2)["decision"], "block")
        self.assertEqual(hooks.handle(self.event("Stop"), 2), {})

    def test_stale_handoff(self):
        self.write_handoff()
        hooks.handle(self.event(), 1)
        self.assertEqual(hooks.handle(self.event("Stop"), 1)["decision"], "block")

    def test_fresh_handoff_and_stop_active(self):
        hooks.handle(self.event(), 1)
        self.write_handoff()
        self.assertEqual(hooks.handle(self.event("Stop"), 1), {})
        self.assertEqual(hooks.handle(self.event("Stop", stop_hook_active=True), 1), {})

    def test_precompact_session_isolation(self):
        self.assertIn("hookSpecificOutput", hooks.handle(self.event("PreCompact")))
        hooks.handle(self.event(session_id="two"))
        self.assertTrue(self.state()["due"])
        self.assertFalse(self.state("two")["due"])

    def test_concurrent_updates(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda i: hooks.handle(self.event(tool_use_id=str(i))), range(32)))
        self.assertEqual(self.state()["steps"], 32)

    def test_malformed_hook_fails_open(self):
        result = subprocess.run([sys.executable, str(ROOT / "scripts/relay.py"), "hook"],
                                input="private-invalid-json", capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), {})
        self.assertNotIn("private-invalid-json", result.stderr)


class AppServerTests(Project):
    def command(self, mode="ok"):
        return [sys.executable, str(ROOT / "tests/fake_appserver.py"), mode, str(self.project / "rpc.jsonl")]

    def messages(self):
        return [json.loads(line) for line in (self.project / "rpc.jsonl").read_text().splitlines()]

    def test_readonly_idempotency_and_no_private_receipt(self):
        self.write_handoff()
        self.assertEqual(appserver.start(self.project, command=self.command())["status"], "completed")
        messages = self.messages()
        thread = next(m for m in messages if m.get("method") == "thread/start")
        turn = next(m for m in messages if m.get("method") == "turn/start")
        self.assertEqual(thread["params"]["sandbox"], "read-only")
        self.assertEqual(turn["params"]["approvalPolicy"], "never")
        self.assertEqual(turn["params"]["sandboxPolicy"], {"type": "readOnly"})
        self.assertIn(document(), turn["params"]["input"][0]["text"])
        with self.assertRaises(core.RelayError):
            appserver.start(self.project, command=self.command())
        self.assertEqual(messages, self.messages())
        receipt = next((self.project / ".session-relay").glob("receipt-*.json")).read_text()
        self.assertNotIn("Verified project fact", receipt)

    def test_early_notification_preserved(self):
        self.write_handoff()
        self.assertEqual(appserver.start(self.project, timeout=3, command=self.command("early"))["status"], "completed")

    def test_approval_denied(self):
        self.write_handoff()
        appserver.start(self.project, command=self.command("approval"))
        denied = next(m for m in self.messages() if m.get("id") == "server-approval")
        self.assertIn("error", denied)
        self.assertNotIn("result", denied)

    def test_failures_leave_receipts(self):
        for mode in ("failed-turn", "timeout", "disconnect", "error", "invalid"):
            with self.subTest(mode=mode):
                self.write_handoff(mode)
                with self.assertRaises(core.RelayError):
                    appserver.start(self.project, timeout=0.5, command=self.command(mode))
        for path in (self.project / ".session-relay").glob("receipt-*.json"):
            self.assertEqual(json.loads(path.read_text())["status"], "uncertain-or-failed")

    def test_blocked_write_times_out(self):
        self.write_handoff("x" * 100000)
        with self.assertRaises(core.RelayError):
            appserver.start(self.project, timeout=0.5, command=self.command("no-read"))

    def test_invalid_identifier_shape(self):
        for result in ({}, {"thread": None}, {"thread": "invalid"}, {"thread": {"id": []}}):
            with self.assertRaises(core.RelayError):
                appserver.identifier(result, "thread")


class PublicationTests(Project):
    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.project), *args], check=True, capture_output=True)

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
        for surface in ("portable", "codex-local"):
            path = package.build(surface, self.project)
            self.assertEqual(path.read_bytes(), package.build(surface, self.project).read_bytes())
            with zipfile.ZipFile(path) as archive:
                self.assertFalse(any(preflight.forbidden(n) for n in archive.namelist()))
                self.assertEqual("hooks/hooks.json" in archive.namelist(), surface == "codex-local")
                manifest = json.loads(archive.read("plugin.json"))
                self.assertEqual("com.openai.codex" in manifest, surface == "codex-local")
                extracted = self.project / surface
                archive.extractall(extracted)
            result = subprocess.run([sys.executable, str(extracted / "scripts/relay.py"), "--version"],
                                    cwd=extracted, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "0.1.0")
            if surface == "codex-local":
                config = json.loads((extracted / "hooks/hooks.json").read_text())
                for groups in config["hooks"].values():
                    command = groups[0]["hooks"][0]["command"].replace("$" + "{PLUGIN_ROOT}", "/plugin root")
                    self.assertEqual(shlex.split(command), ["python", "/plugin root/scripts/relay.py", "hook"])


if __name__ == "__main__":
    unittest.main()
