import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from types import SimpleNamespace
import urllib.error
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from session_relay import __version__, integrity


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


class OnlineInstallerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.online = module("online_installer", ROOT / "scripts/install_online.py")
        self.package = module("online_package_fixture", ROOT / "scripts/package.py")
        self.archive = self.package.build("codex-local", self.root / "artifacts")
        with zipfile.ZipFile(self.archive) as stream:
            self.members = {name: stream.read(name) for name in stream.namelist()}
        self.workspace = self.root / "工作区 & space"
        self.workspace.mkdir()

    def rewrite(self, mutate=None, *, inventory=True, infos=None):
        members = dict(self.members)
        if mutate:
            mutate(members)
        if inventory:
            value = json.loads(members[self.online.INVENTORY])
            value["files"] = {name: hashlib.sha256(data).hexdigest() for name, data in members.items()
                              if name != self.online.INVENTORY}
            members[self.online.INVENTORY] = json.dumps(value).encode()
        archive = self.root / "fixture.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as stream:
            for name, data in members.items():
                info = zipfile.ZipInfo(name)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                if infos:
                    infos(info)
                stream.writestr(info, data)
        return archive

    def fetcher(self, archive=None, *, bad_sum=False):
        archive = archive or self.archive
        fingerprint = "0" * 64 if bad_sum else hashlib.sha256(archive.read_bytes()).hexdigest()
        filename = self.online.release_urls(__version__, "github")[0]
        calls = []
        def fetch(url, destination, limit, source):
            calls.append((url, source))
            if url.endswith("SHA256SUMS"):
                destination.write_text(fingerprint + "  " + filename + "\n", encoding="utf-8")
            else:
                shutil.copyfile(archive, destination)
        return fetch, calls

    def test_fixed_urls_channel_choice_and_version_validation(self):
        self.assertEqual(self.online.VERSION, __version__)
        self.assertEqual(self.online.BUNDLE_FILES, integrity.expected_files("codex-local"))
        direct = self.online.release_urls(__version__, "github")
        proxy = self.online.release_urls(__version__, "gh-proxy")
        self.assertEqual(proxy[0], direct[0])
        self.assertEqual(proxy[1:], tuple("https://gh-proxy.com/" + url for url in direct[1:]))
        self.assertIn("/releases/download/v" + __version__ + "/", direct[1])
        for version in ("latest", "0.2.8", "1.0.0/other", None, "9" * 40 + ".0.0"):
            with self.subTest(version=version), self.assertRaises(self.online.InstallError):
                self.online.release_urls(version, "github")

    def test_url_validation_never_throws_for_malformed_ports_and_hosts(self):
        invalid = ("https://github.com:invalid/test", "https://github.com:65536/x",
                   "https://[bad/x", "http://github.com/x", "https://github.com.evil.invalid/x",
                   "https://name:" + "pass" + "@github.com/x", "https://github.com/x#fragment",
                   "https://github.com/\npath", "https://gh-proxy.com/x", None)
        for url in invalid:
            with self.subTest(url=url):
                self.assertFalse(self.online.allowed_url(url, "github"))
        self.assertTrue(self.online.allowed_url("https://github.com:443/x", "github"))
        self.assertTrue(self.online.allowed_url("https://gh-proxy.com/x", "gh-proxy"))
        self.assertFalse(self.online.allowed_url("https://github.com/x", "unknown"))

    def test_interactive_and_explicit_channels_never_choose_implicitly(self):
        result = {"status": "fixture"}
        for choice, expected in (("1", "github"), ("2", "gh-proxy")):
            with mock.patch("builtins.input", return_value=choice), \
                    mock.patch.object(self.online, "install", return_value=result) as install, \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(self.online.main(["--workspace", str(self.workspace)]), 0)
            self.assertEqual(install.call_args.args[1], expected)
        with mock.patch("builtins.input") as ask, \
                mock.patch.object(self.online, "install", return_value=result) as install, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.online.main(["--source", "gh-proxy", "--no-open"]), 0)
        ask.assert_not_called()
        self.assertEqual(install.call_args.kwargs, {"open_review": False})
        for answer in ("", "3", "github"):
            with mock.patch("builtins.input", return_value=answer), \
                    mock.patch.object(self.online, "install") as install, \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(self.online.main([]), 1)
            install.assert_not_called()

    def test_single_file_runs_outside_repository_and_matches_release_artifact(self):
        standalone = self.root / "standalone.py"
        source = (ROOT / "scripts/install_online.py").read_bytes().replace(b"\r\n", b"\n")
        standalone.write_bytes(source)
        environment = dict(os.environ, PYTHONUTF8="0", PYTHONIOENCODING="cp1252")
        result = subprocess.run([sys.executable, str(standalone), "--help"], cwd=self.root,
                                env=environment, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--source", result.stdout)
        self.assertIn("显示帮助并退出", result.stdout)
        self.assertNotIn("show this help", result.stdout)
        self.assertEqual((self.archive.parent / "install_online.py").read_bytes(), source)
        sums = (self.archive.parent / "SHA256SUMS").read_text()
        self.assertEqual(self.online.checksum(sums, "install_online.py"), hashlib.sha256(source).hexdigest())

    def test_download_failure_stops_without_fallback_or_installation(self):
        fetch = mock.Mock(side_effect=self.online.InstallError("offline fixture"))
        runner = mock.Mock()
        with self.assertRaises(self.online.InstallError):
            self.online.install(__version__, "gh-proxy", self.workspace, fetch=fetch, runner=runner)
        fetch.assert_called_once()
        self.assertTrue(fetch.call_args.args[0].startswith("https://gh-proxy.com/"))
        runner.assert_not_called()
        self.assertFalse((self.workspace / ".agents").exists())

    def assert_workspace_rejected_before_download(self, workspace):
        fetch, runner = mock.Mock(), mock.Mock()
        original = list(self.workspace.iterdir())
        with mock.patch.object(self.online.tempfile, "TemporaryDirectory") as temporary, \
                self.assertRaises(self.online.InstallError):
            self.online.install(__version__, "github", workspace, fetch=fetch, runner=runner)
        fetch.assert_not_called()
        runner.assert_not_called()
        temporary.assert_not_called()
        self.assertEqual(list(self.workspace.iterdir()), original)

    def test_missing_file_and_parent_traversal_workspaces_stop_before_download(self):
        file = self.root / "regular-file"
        file.write_text("fixture", encoding="utf-8")
        for workspace in (self.root / "missing", file, self.workspace / ".." / self.workspace.name):
            with self.subTest(name=workspace.name):
                self.assert_workspace_rejected_before_download(workspace)

    def test_linked_workspace_and_ancestor_stop_before_download(self):
        alias = self.root / "linked-workspace"
        try:
            alias.symlink_to(self.workspace, target_is_directory=True)
        except OSError:
            self.skipTest("Directory symlinks unavailable")
        self.addCleanup(alias.unlink)
        child = self.workspace / "child"
        child.mkdir()
        for workspace in (alias, alias / "child"):
            with self.subTest(leaf=workspace == alias):
                self.assert_workspace_rejected_before_download(workspace)

    @unittest.skipUnless(sys.platform == "win32", "Windows junction regression")
    def test_windows_junction_workspace_and_ancestor_stop_before_download(self):
        import _winapi
        junction = self.root / "junction-workspace"
        _winapi.CreateJunction(str(self.workspace), str(junction))
        self.addCleanup(junction.rmdir)
        child = self.workspace / "child"
        child.mkdir()
        for workspace in (junction, junction / "child"):
            with self.subTest(leaf=workspace == junction):
                self.assert_workspace_rejected_before_download(workspace)

    def test_reparse_attributes_and_unreadable_ancestors_stop_before_download(self):
        original = Path.lstat
        for candidate in (self.workspace, self.workspace.parent):
            def reparse(path):
                result = original(path)
                if path == candidate:
                    return SimpleNamespace(st_mode=result.st_mode, st_file_attributes=0x400)
                return result
            with self.subTest(leaf=candidate == self.workspace), \
                    mock.patch.object(Path, "lstat", reparse):
                self.assert_workspace_rejected_before_download(self.workspace)
        with mock.patch.object(Path, "lstat", side_effect=PermissionError("fixture")):
            self.assert_workspace_rejected_before_download(self.workspace)

    def test_workspace_rechecked_after_download_before_starting_offline_installer(self):
        fetch, calls = self.fetcher()
        original = Path.lstat
        def changed(path):
            result = original(path)
            if len(calls) == 2 and path == self.workspace:
                return SimpleNamespace(st_mode=result.st_mode, st_file_attributes=0x400)
            return result
        runner = mock.Mock()
        with mock.patch.object(Path, "lstat", changed), self.assertRaises(self.online.InstallError):
            self.online.install(__version__, "github", self.workspace, fetch=fetch, runner=runner)
        self.assertEqual(len(calls), 2)
        runner.assert_not_called()
        self.assertEqual(list(self.workspace.iterdir()), [])

    def test_relative_workspace_keeps_lexical_path_for_offline_installer(self):
        previous = Path.cwd()
        try:
            os.chdir(self.root)
            fetch, _ = self.fetcher()
            runner = mock.Mock(return_value=subprocess.CompletedProcess([], 0))
            with mock.patch.object(Path, "resolve", side_effect=AssertionError("Path identity lost")):
                self.online.install(__version__, "github", Path(self.workspace.name),
                                    open_review=False, fetch=fetch, runner=runner)
            command = runner.call_args.args[0]
            self.assertEqual(command[command.index("--workspace") + 1], str(self.workspace))
        finally:
            os.chdir(previous)

    def test_checksum_mismatch_or_oversized_download_never_runs_installer(self):
        for bad_sum, maximum in ((True, self.online.MAX_ARCHIVE), (False, 1)):
            fetch, _ = self.fetcher(bad_sum=bad_sum)
            runner = mock.Mock()
            with mock.patch.object(self.online, "MAX_ARCHIVE", maximum), self.assertRaises(self.online.InstallError):
                self.online.install(__version__, "github", self.workspace, fetch=fetch, runner=runner)
            runner.assert_not_called()

    def test_checksum_requires_exact_unique_target(self):
        filename = self.archive.name
        row = "a" * 64 + "  " + filename
        self.assertEqual(self.online.checksum(row, filename), "a" * 64)
        for text in ("", row + "\n" + row, "broken  " + filename, "a" * 64 + "  other.zip"):
            with self.assertRaises(self.online.InstallError):
                self.online.checksum(text, filename)

    def test_path_traversal_aliases_and_links_are_rejected_before_writes(self):
        for name in ("../escape.py", "/absolute.py", "scripts\\evil.py", "C:/evil.py",
                     "scripts/./evil.py", "scripts/install.py.", "scripts/NUL.py",
                     "HANDOFF.md", ".session-relay/state.json", "PLUGIN.JSON"):
            archive = self.rewrite(lambda members: members.update({name: b"bad"}))
            target = self.root / "invalid-output"
            with self.subTest(name=name), self.assertRaises(self.online.InstallError):
                self.online.extract_verified(archive, target, __version__)
            self.assertFalse(target.exists())
        archive = self.rewrite(infos=lambda info: setattr(info, "external_attr", 0o120777 << 16))
        with self.assertRaises(self.online.InstallError):
            self.online.extract_verified(archive, target, __version__)
        self.assertFalse(target.exists())

    def test_malformed_inventory_missing_extra_wrong_version_and_hash_are_rejected(self):
        original = json.loads(self.members[self.online.INVENTORY])
        invalid = ([], {**original, "schema": True}, {**original, "extra": True},
                   {**original, "version": "9.9.9"}, {**original, "surface": "portable"},
                   {**original, "files": {**original["files"], "README.md": "0" * 64}},
                   {**original, "files": {**original["files"], "README.md": []}})
        for value in invalid:
            archive = self.rewrite(lambda members: members.update({self.online.INVENTORY: json.dumps(value).encode()}),
                                   inventory=False)
            target = self.root / "invalid-output"
            with self.subTest(value_type=type(value).__name__), self.assertRaises(self.online.InstallError):
                self.online.extract_verified(archive, target, __version__)
            self.assertFalse(target.exists())
        for mutation in (lambda m: m.pop("scripts/install.py"),
                         lambda m: m.update({"extra.py": b"extra"}),
                         lambda m: m.update({self.online.INVENTORY: b'{"schema":1,"schema":1}'})):
            archive = self.rewrite(mutation, inventory=False)
            with self.assertRaises(self.online.InstallError):
                self.online.extract_verified(archive, target, __version__)

    def test_manifest_and_source_versions_are_checked_before_extraction(self):
        for name in ("plugin.json", ".codex-plugin/plugin.json", "pyproject.toml",
                     "src/session_relay/__init__.py", "scripts/install_online.py"):
            archive = self.rewrite(lambda members: members.update({name: members[name].replace(__version__.encode(), b"9.9.9")}))
            target = self.root / "invalid-output"
            with self.subTest(name=name), self.assertRaises(self.online.InstallError):
                self.online.extract_verified(archive, target, __version__)
            self.assertFalse(target.exists())

    def test_invalid_zip_file_limit_and_unsupported_compression_are_rejected(self):
        target = self.root / "invalid-output"
        archive = self.root / "bad.zip"
        archive.write_bytes(b"not a zip")
        with self.assertRaises(self.online.InstallError):
            self.online.extract_verified(archive, target, __version__)
        with mock.patch.object(self.online, "MAX_FILE", 1), self.assertRaises(self.online.InstallError):
            self.online.extract_verified(self.archive, target, __version__)
        archive = self.rewrite(infos=lambda info: setattr(info, "compress_type", zipfile.ZIP_BZIP2))
        with self.assertRaises(self.online.InstallError):
            self.online.extract_verified(archive, target, __version__)
        self.assertFalse(target.exists())

    def test_mock_downloaded_real_artifact_runs_real_offline_registration_on_both_channels(self):
        for source in ("github", "gh-proxy"):
            workspace = self.workspace / source
            workspace.mkdir()
            fetch, calls = self.fetcher()
            completed = []
            def runner(command, **kwargs):
                result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", **kwargs)
                self.assertEqual(result.returncode, 0, result.stderr)
                completed.append(json.loads(result.stdout))
                return result
            result = self.online.install(__version__, source, workspace, open_review=False, fetch=fetch, runner=runner)
            self.assertEqual(result["status"], "client-install-and-trust-required")
            self.assertEqual([chosen for _, chosen in calls], [source, source])
            self.assertEqual(completed[0]["status"], "local-marketplace-ready-client-install-and-trust-required")
            catalog = json.loads((workspace / ".agents/plugins/marketplace.json").read_text(encoding="utf-8"))
            installed = workspace / catalog["plugins"][0]["source"]["path"]
            self.assertEqual(integrity.verify(installed)["version"], __version__)
            self.assertFalse((workspace / ".codex/config.toml").exists())

    def test_failed_local_registration_is_reported_and_review_is_explicitly_passed(self):
        fetch, _ = self.fetcher()
        runner = mock.Mock(return_value=subprocess.CompletedProcess([], 1))
        with self.assertRaises(self.online.InstallError):
            self.online.install(__version__, "github", self.workspace, fetch=fetch, runner=runner)
        self.assertIn("--open", runner.call_args.args[0])

    def test_download_rejects_redirects_final_hosts_and_size_without_network(self):
        online = self.online
        handlers = []
        class Response(io.BytesIO):
            def geturl(self):
                return self.final_url
        response = Response(b"oversized fixture")
        response.final_url = "https://github.com/asset"
        opener = mock.Mock()
        opener.open.return_value = response
        def build(handler):
            handlers.append(handler)
            return opener
        with mock.patch.object(online.urllib.request, "build_opener", side_effect=build):
            with self.assertRaises(online.InstallError):
                online.download("https://github.com/asset", self.root / "download", 2, "github")
        request = urllib.request.Request("https://github.com/asset")
        with self.assertRaises(online.InstallError):
            handlers[0].redirect_request(request, None, 302, "Found", {}, "https://evil.invalid/x")
        redirected = handlers[0].redirect_request(request, None, 302, "Found", {},
                                                   "https://release-assets.githubusercontent.com/x")
        self.assertEqual(redirected.full_url, "https://release-assets.githubusercontent.com/x")
        response = Response(b"x")
        response.final_url = "https://evil.invalid/asset"
        opener.open.return_value = response
        with mock.patch.object(online.urllib.request, "build_opener", return_value=opener), \
                self.assertRaises(online.InstallError):
            online.download("https://github.com/asset", self.root / "foreign", 2, "github")
        opener.open.side_effect = urllib.error.URLError("fixture")
        with mock.patch.object(online.urllib.request, "build_opener", return_value=opener), \
                self.assertRaisesRegex(online.InstallError, "未自动切换通道"):
            online.download("https://github.com/asset", self.root / "failed", 2, "github")
