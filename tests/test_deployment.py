import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from session_relay import __version__, core, installer, integrity, production
from session_relay.cli import main


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        spec = importlib.util.spec_from_file_location("package", ROOT / "scripts/package.py")
        self.package = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.package)

    def bundle(self, surface="codex-local"):
        archive = self.package.build(surface, self.root / "artifacts")
        bundle = self.root / ("source-" + surface)
        with zipfile.ZipFile(archive) as stream:
            stream.extractall(bundle)
        return bundle

    def test_offline_install_both_surfaces_and_refuse_overwrite(self):
        self.assertFalse((ROOT / ".agents/plugins/marketplace.json").exists())
        for surface in ("portable", "codex-local"):
            bundle = self.bundle(surface)
            local = json.loads((bundle / ".agents/plugins/marketplace.json").read_bytes())
            self.assertEqual(local["name"], "session-relay-local")
            self.assertEqual(len(local["plugins"]), 1)
            entry = local["plugins"][0]
            self.assertEqual(entry["source"], {"source": "local", "path": "./"})
            self.assertEqual(entry["policy"]["authentication"], "ON_INSTALL")
            self.assertEqual(entry["category"], "Productivity")
            for private in (".git", "HANDOFF.md", ".session-relay", "dist", "tests", "AGENTS.md", "scripts/review_desktop.py"):
                self.assertFalse((bundle / private).exists())
            target = self.root / ("space & 中文-" + surface)
            result = subprocess.run([sys.executable, str(bundle / "scripts/install.py"),
                                     "--bundle", str(bundle), "--destination", str(target)],
                                    capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"], "files-installed-client-activation-required")
            self.assertEqual(integrity.verify(target)["surface"], surface)
            check = subprocess.run([sys.executable, str(target / "scripts/relay.py"),
                                    "verify", "--bundle", str(target)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(check.returncode, 0, check.stderr)
            self.assertFalse(list(target.rglob("__pycache__")))
            with self.assertRaises(core.RelayError):
                installer.install(bundle, target)
            self.assertEqual(integrity.verify(target)["surface"], surface)

    def test_extra_content_missing_files_and_noncanonical_inventory_rejected(self):
        bundle = self.bundle()
        extra = bundle / "unexpected"
        extra.mkdir()
        with self.assertRaises(core.RelayError):
            integrity.verify(bundle)
        extra.rmdir()
        inventory_path = bundle / integrity.INVENTORY
        original = inventory_path.read_text(encoding="utf-8")
        value = json.loads(original)
        checksum = value["files"].pop("README.md")
        for name in ("../README.md", "./README.md", "README.MD", "C:/README.md", "x\\README.md"):
            changed = {**value, "files": {**value["files"], name: checksum}}
            inventory_path.write_text(json.dumps(changed), encoding="utf-8")
            with self.subTest(name=name), self.assertRaises(core.RelayError):
                integrity.verify(bundle)
        inventory_path.write_text(original, encoding="utf-8")
        (bundle / "README.md").unlink()
        with self.assertRaises(core.RelayError):
            installer.install(bundle, self.root / "incomplete")

    def desktop_review(self, project, cache, expected=0):
        result = subprocess.run([sys.executable, str(ROOT / "scripts/review_desktop.py"),
                                 "--project", str(project), "--cache-root", str(cache)],
                                env={**os.environ, "CODEX_THREAD_ID": "review-fixture"},
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, expected, result.stderr)
        for private in (str(self.root), self.root.as_posix(), "review-fixture", core.digest("review-fixture"),
                        "private content"):
            self.assertNotIn(private, result.stdout + result.stderr)
        return json.loads(result.stdout) if not expected else result.stdout

    def test_desktop_review_separates_workspace_count_from_project_and_cache(self):
        bundle = self.bundle()
        installer.setup(bundle, self.root)
        project = self.root / "target"
        project.mkdir()
        production.configure(project, desktop_workspace=self.root)
        key = core.digest("review-fixture")
        parent = self.root / ".session-relay"
        core.save_json(parent / ("binding-" + key + ".json"), {"schema": 1, "project": project.as_posix()})
        core.save_json(parent / (key + ".json"), {"steps": 17, "seen": ["private content"]})
        cache = self.root / "cache"
        cache.mkdir()
        installer.install(bundle, cache / "local")
        old = cache / "0.2.1"
        old.mkdir()
        core.save_json(old / "plugin.json", {"version": "0.2.1"})
        (old / "hooks").mkdir()
        core.save_json(old / "hooks/hooks.json", {"hooks": {"Stop": [], "private content": []}})
        (old / "HANDOFF.md").write_bytes(b"\xffprivate content")
        (cache / "unrelated").mkdir()
        def snapshot():
            return {path: path.stat().st_mtime_ns for path in self.root.rglob("*")}
        before = snapshot()
        report = self.desktop_review(project, cache)
        self.assertEqual(snapshot(), before)
        self.assertEqual(report["workspace"], {"steps": 17, "observed_events": []})
        self.assertTrue(report["project"]["workspace_routes_to_project"])
        self.assertIsNone(report["project"]["counter"])
        self.assertIsNone(report["project"]["workspace_contribution"])
        self.assertEqual(report["project"]["effective_steps"], 0)
        self.assertEqual(report["project"]["observed_events"], [])
        older, local = report["caches"]
        self.assertEqual(older["manifest_versions"], ["0.2.1", None])
        self.assertIsNone(older["inventory_version"])
        self.assertEqual(older["registered_events"], ["Stop"])
        self.assertEqual(older["development_entries"], ["HANDOFF.md"])
        self.assertFalse(older["matches_deployment"])
        self.assertIsNone(older["runtime_matches_source"])
        self.assertTrue(local["matches_deployment"])
        self.assertTrue(local["runtime_matches_source"])
        self.assertTrue(report["deployment"]["runtime_matches_source"])
        self.assertEqual(len(local["registered_events"]), 8)
        self.assertEqual(local["registered_events"], report["deployment"]["registered_events"])

    def test_review_keeps_project_results_with_unreadable_workspace_history(self):
        installer.setup(self.bundle(), self.root)
        project = self.root / "configured"
        project.mkdir()
        production.configure(project, desktop_workspace=self.root)
        key = core.digest("review-fixture")
        parent = self.root / ".session-relay"
        core.save_json(parent / ("binding-" + key + ".json"), {"schema": 1, "project": project.as_posix()})
        counter = parent / (key + ".json")
        record = parent / ("observed-" + __version__ + "-" + key + ".json")
        state = {"steps": 7, "seen": [], "due": False, "prompted": False}
        core.save_json(project / ".session-relay" / counter.name, state)
        counter.write_bytes(b"private content")
        report = self.desktop_review(project, self.root / "missing-cache")
        self.assertEqual(report["workspace"], {"steps": None, "observed_events": []})
        self.assertEqual(report["project"]["effective_steps"], 7)
        self.assertIsNone(report["project"]["workspace_contribution"])
        self.assertEqual(counter.read_bytes(), b"private content")
        core.save_json(counter, {**state, "steps": 2})
        record.write_bytes(b"private content")
        report = self.desktop_review(project, self.root / "missing-cache")
        self.assertEqual(report["workspace"], {"steps": 2, "observed_events": None})
        self.assertEqual(report["project"]["effective_steps"], 9)
        self.assertEqual(record.read_bytes(), b"private content")

    def test_review_compares_counter_writes_with_matching_cache_without_assuming_delivery(self):
        bundle = self.bundle()
        installer.setup(bundle, self.root)
        production.configure(self.root, desktop_workspace=self.root)
        cache = self.root / "cache" / installer.MARKETPLACE_NAME / "session-relay"
        cache.mkdir(parents=True)
        cached = cache / __version__
        installer.install(bundle, cached)
        counter = self.root / ".session-relay" / (core.digest("review-fixture") + ".json")

        def order():
            return self.desktop_review(self.root, cache)["caches"][0]["project_counter_write_vs_cache_dir"]

        self.assertEqual(order(), "unknown")
        self.assertFalse(counter.exists())
        core.save_json(counter, {"steps": 56, "prompted": False, "due": False})
        timestamp = 1700000000
        os.utime(cached, (timestamp, timestamp))
        for delta, expected in ((-10, "before"), (0, "same-time"), (10, "after")):
            os.utime(counter, (timestamp + delta, timestamp + delta))
            self.assertEqual(order(), expected)
        (cached / "README.md").write_bytes(b"private content")
        self.assertEqual(order(), "unknown")

    def test_desktop_review_requires_same_content_and_unambiguous_catalog(self):
        bundle = self.bundle()
        installer.setup(bundle, self.root)
        production.configure(self.root, desktop_workspace=self.root)
        cache = self.root / "cache"
        cache.mkdir()
        cached = cache / __version__
        installer.install(bundle, cached)
        (cached / "README.md").write_bytes(b"private content")
        changed = self.desktop_review(self.root, cache)["caches"][0]
        self.assertFalse(changed["matches_deployment"])
        self.assertFalse(changed["candidate_inventory_valid"])
        path = cached / integrity.INVENTORY
        inventory = core.load_json(path, {})
        inventory["files"]["README.md"] = hashlib.sha256(b"private content").hexdigest()
        core.save_json(path, inventory)
        changed = self.desktop_review(self.root, cache)["caches"][0]
        self.assertTrue(changed["candidate_inventory_valid"])
        self.assertFalse(changed["matches_deployment"])
        catalog = self.root / ".agents/plugins/marketplace.json"
        value = core.load_json(catalog, {})
        value["plugins"] *= 2
        core.save_json(catalog, value)
        self.assertEqual(self.desktop_review(self.root, cache, expected=1), "")
        self.assertFalse((self.root / "incomplete").exists())

    def test_review_identifies_same_version_with_different_hook_code(self):
        bundle = self.bundle()
        installer.setup(bundle, self.root)
        production.configure(self.root, desktop_workspace=self.root)
        cache = self.root / "cache"
        cache.mkdir()
        cached = cache / __version__
        installer.install(bundle, cached)
        inventory = core.load_json(cached / integrity.INVENTORY, {})
        for name in ("src/session_relay/hooks.py", "hooks/hooks.json", "scripts/relay.py"):
            with self.subTest(name=name):
                path = cached / name
                original = path.read_bytes()
                path.write_bytes(original + b" ")
                inventory["files"][name] = hashlib.sha256(path.read_bytes()).hexdigest()
                core.save_json(cached / integrity.INVENTORY, inventory)
                report = self.desktop_review(self.root, cache)
                self.assertTrue(report["deployment"]["runtime_matches_source"])
                found = report["caches"][0]
                self.assertTrue(found["candidate_inventory_valid"])
                self.assertTrue(found["manifests_match_source"])
                self.assertFalse(found["runtime_matches_source"])
                path.write_bytes(original)
                inventory["files"][name] = hashlib.sha256(original).hexdigest()

    def test_review_distinguishes_same_version_metadata_and_checks_inventory_suffix(self):
        bundle = self.bundle()
        installer.setup(bundle, self.root)
        production.configure(self.root, desktop_workspace=self.root)
        catalog = self.root / ".agents/plugins/marketplace.json"
        value = core.load_json(catalog, {})
        source = value["plugins"][0]["source"]
        base = source["path"]
        suffix = hashlib.sha256((bundle / integrity.INVENTORY).read_bytes()).hexdigest()[:12]
        source["path"] = base + "-" + suffix
        installer.install(bundle, self.root / source["path"])
        core.save_json(catalog, value)
        cache = self.root / "cache"
        cache.mkdir()
        old = cache / __version__
        installer.install(bundle, old)
        inventory = core.load_json(old / integrity.INVENTORY, {})
        for name in ("plugin.json", ".codex-plugin/plugin.json"):
            path = old / name
            manifest = core.load_json(path, {})
            manifest.pop("repository")
            core.save_json(path, manifest)
            inventory["files"][name] = hashlib.sha256(path.read_bytes()).hexdigest()
        core.save_json(old / integrity.INVENTORY, inventory)
        report = self.desktop_review(self.root, cache)
        self.assertTrue(report["deployment"]["manifests_match_source"])
        self.assertTrue(report["caches"][0]["candidate_inventory_valid"])
        self.assertFalse(report["caches"][0]["manifests_match_source"])
        self.assertFalse(report["matching_cache_found"])
        source["path"] = base + "-" + ("0" if suffix[0] != "0" else "1") + suffix[1:]
        installer.install(bundle, self.root / source["path"])
        core.save_json(catalog, value)
        self.assertEqual(self.desktop_review(self.root, cache, expected=1), "")

    def test_marketplace_review_needs_no_project_and_never_echoes_unknown_authors(self):
        bundle = self.bundle()
        installer.setup(bundle, self.root)
        cache = self.root / "cache" / installer.MARKETPLACE_NAME / "session-relay"

        def review():
            result = subprocess.run([sys.executable, str(ROOT / "scripts/review_desktop.py"),
                                     "--marketplace-root", str(self.root), "--cache-root", str(cache)],
                                    capture_output=True, text=True, encoding="utf-8", check=True)
            self.assertNotIn("private content", result.stdout + result.stderr)
            self.assertNotIn(str(self.root), result.stdout + result.stderr)
            return json.loads(result.stdout)

        report = review()
        self.assertNotIn("project", report)
        self.assertNotIn("workspace", report)
        self.assertTrue(report["deployment"]["developer_matches"])
        self.assertTrue(report["cache_path_matches_plugin"])
        self.assertFalse(report["marketplace_at_git_root"])
        self.assertFalse(report["matching_cache_found"])
        self.assertFalse(cache.exists())
        (self.root / ".git").mkdir()
        cache.mkdir(parents=True)
        installer.install(bundle, cache / __version__)
        report = review()
        self.assertTrue(report["marketplace_at_git_root"])
        self.assertTrue(report["matching_cache_found"])
        self.assertTrue(report["caches"][0]["developer_matches"])
        for file, fields in (("plugin.json", ("author",)),
                             ("plugin.json", ("extensions", "com.openai", "interface")),
                             (".codex-plugin/plugin.json", ("interface",))):
            with self.subTest(file=file, fields=fields):
                path = cache / __version__ / file
                original = path.read_bytes()
                manifest = json.loads(original)
                parent = manifest
                for key in fields[:-1]:
                    parent = parent[key]
                parent[fields[-1]] = "private content"
                core.save_json(path, manifest)
                report = review()
                self.assertFalse(report["matching_cache_found"])
                self.assertFalse(report["caches"][0]["developer_matches"])
                path.write_bytes(original)
        self.assertFalse((self.root / ".session-relay/config.json").exists())

    def test_check_other_markets_is_explicit_read_only_and_distinguishes_old_source(self):
        bundle = self.bundle()
        installer.setup(bundle, self.root)
        other = self.root / "private content"
        relative = "./.session-relay/plugins/session-relay-0.2.1-codex-local"
        old = other / relative
        (old / ".codex-plugin").mkdir(parents=True)
        for name in ("plugin.json", ".codex-plugin/plugin.json"):
            core.save_json(old / name, {"version": "0.2.1", "description": "private content"})
        path = other / ".agents/plugins/marketplace.json"
        path.parent.mkdir(parents=True)
        catalog = {"name": installer.MARKETPLACE_NAME, "plugins": [installer.catalog_entry(relative)]}
        core.save_json(path, catalog)

        def check(*roots):
            cmd = [sys.executable, str(ROOT / "scripts/review_desktop.py"), "--marketplace-root",
                   str(self.root), "--cache-root", str(self.root / "missing-cache")]
            for root in roots:
                cmd.extend(["--also-check-root", str(root)])
            before = {p: p.stat().st_mtime_ns for p in self.root.rglob("*")}
            result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=True)
            self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.root.rglob("*")})
            for private in (str(self.root), self.root.as_posix(), "private content"):
                self.assertNotIn(private, result.stdout + result.stderr)
            return json.loads(result.stdout)["other_marketplaces"]

        self.assertEqual(check(), [])
        self.assertEqual(check(self.root, other, other, self.root / "absent"), [
            {"status": "same-plugin", "entries": 1, "manifest_versions": ["0.2.1", "0.2.1"]},
            {"status": "missing-root"}])
        backup = path.with_suffix(".disabled")
        path.rename(backup)
        self.assertEqual(check(other), [{"status": "no-catalog"}])
        core.save_json(path, {**catalog, "plugins": []})
        self.assertEqual(check(other), [{"status": "same-market"}])
        core.save_json(path, {**catalog, "name": "different"})
        self.assertEqual(check(other), [{"status": "different-market"}])
        core.save_json(path, {**catalog, "plugins": catalog["plugins"] * 2})
        self.assertEqual(check(other), [{"status": "same-plugin", "entries": 2, "manifest_versions": None}])
        core.save_json(path, {**catalog, "plugins": [installer.catalog_entry(str(bundle))]})
        self.assertEqual(check(other), [{"status": "same-plugin", "entries": 1, "manifest_versions": None}])
        core.save_json(path, {**catalog, "plugins": [None]})
        self.assertEqual(check(other), [{"status": "invalid-catalog"}])
        path.write_bytes(b"private content")
        self.assertEqual(check(other), [{"status": "unreadable"}])

    def test_packaging_rejects_consistent_but_wrong_developer(self):
        source = self.bundle()
        (source / "docs/PLUGIN_README.md").write_bytes((source / "README.md").read_bytes())
        for name in ("plugin.json", ".codex-plugin/plugin.json"):
            path = source / name
            path.write_bytes(path.read_bytes().replace(b"cxyqiyue", b"other"))
        with mock.patch.object(self.package, "ROOT", source), self.assertRaisesRegex(core.RelayError, "manifests"):
            self.package.build("codex-local", self.root / "bad")
        self.assertFalse((self.root / "bad").exists())

    def test_packaging_rejects_wrong_detail_targets_and_visible_urls(self):
        source = self.bundle()
        (source / "docs/PLUGIN_README.md").write_bytes((source / "README.md").read_bytes())
        originals = {name: (source / name).read_bytes() for name in ("plugin.json", ".codex-plugin/plugin.json")}
        bad_url = "https://example.invalid"
        changes = (("homepage", bad_url), ("repository", bad_url), ("websiteURL", bad_url),
                   ("category", "Other"), ("longDescription", None),
                   ("shortDescription", self.package.HOMEPAGE),
                   ("longDescription", "说明\n\n" + self.package.REPOSITORY),
                   ("longDescription", "说明\n\n[仓库 ↗](" + bad_url + ")"))
        for key, replacement in changes:
            with self.subTest(key=key, replacement=replacement), mock.patch.object(self.package, "ROOT", source):
                for name, data in originals.items():
                    manifest = json.loads(data)
                    overlay = manifest.get("extensions", {}).get("com.openai", manifest)
                    target = manifest if key in ("homepage", "repository") else overlay["interface"]
                    target[key] = replacement
                    core.save_json(source / name, manifest)
                with self.assertRaisesRegex(core.RelayError, "manifests"):
                    self.package.build("codex-local", self.root / "bad")
                self.assertFalse((self.root / "bad").exists())

    def test_refuses_nested_existing_and_missing_parent_destinations(self):
        bundle = self.bundle()
        for destination in (bundle / "inside", self.root, self.root / "missing/child"):
            with self.subTest(destination=destination), self.assertRaises(core.RelayError):
                installer.install(bundle, destination)
        self.assertEqual(list(self.root.glob(".relay-install-*")), [])

    def test_source_change_during_copy_is_rejected_and_staging_cleaned(self):
        bundle = self.bundle()
        original = installer.file_bytes
        def changed(path):
            return b"changed" if path.name == "README.md" else original(path)
        with mock.patch.object(installer, "file_bytes", side_effect=changed), self.assertRaises(core.RelayError):
            installer.install(bundle, self.root / "changed")
        self.assertFalse((self.root / "changed").exists())
        self.assertEqual(list(self.root.glob(".relay-install-*")), [])

    def test_linked_ancestor_is_rejected_before_resolution(self):
        bundle = self.bundle()
        alias = self.root / "alias"
        try:
            alias.symlink_to(bundle, target_is_directory=True)
        except OSError:
            self.skipTest("Directory symlinks unavailable")
        with self.assertRaises(core.RelayError):
            integrity.verify(alias)
        with self.assertRaises(core.RelayError):
            installer.install(bundle, alias / "child")

    def test_workspace_setup_merges_and_repeats_without_changing_client_settings(self):
        bundle = self.bundle()
        workspace = self.root / "工作目录 & space"
        workspace.mkdir()
        catalog_path = workspace / ".agents/plugins/marketplace.json"
        catalog_path.parent.mkdir(parents=True)
        existing = {"name": "team-local", "owner": "keep", "plugins": [
            {"name": "other", "source": {"source": "local", "path": "./other"}}]}
        original = json.dumps(existing)
        catalog_path.write_text(original, encoding="utf-8")
        result = installer.setup(bundle, workspace)
        self.assertEqual(result["plugin"], "session-relay@team-local")
        registered = json.loads(catalog_path.read_text(encoding="utf-8"))
        self.assertEqual(registered["plugins"][0], existing["plugins"][0])
        self.assertEqual(registered["owner"], "keep")
        path = registered["plugins"][1]["source"]["path"]
        self.assertTrue(path.startswith("./.session-relay/plugins/"))
        self.assertNotIn("..", Path(path).parts)
        self.assertEqual(integrity.verify(workspace / path)["version"], __version__)
        before = catalog_path.read_bytes()
        self.assertEqual(installer.setup(bundle, workspace), result)
        self.assertEqual(catalog_path.read_bytes(), before)
        backups = list((workspace / ".session-relay/backups").glob("*.json"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(encoding="utf-8"), original)
        self.assertFalse((workspace / ".codex/config.toml").exists())

    def test_catalog_conflict_requires_explicit_replace_and_keeps_backup(self):
        bundle = self.bundle()
        workspace = self.root / "workspace"
        catalog_path = workspace / ".agents/plugins/marketplace.json"
        catalog_path.parent.mkdir(parents=True)
        original = json.dumps({"name": "existing", "plugins": [
            {"name": "session-relay", "source": {"source": "local", "path": "./old"},
             "policy": {"installation": "AVAILABLE"}}]})
        catalog_path.write_text(original, encoding="utf-8")
        with self.assertRaises(core.RelayError):
            installer.setup(bundle, workspace)
        self.assertEqual(catalog_path.read_text(encoding="utf-8"), original)
        self.assertFalse((workspace / ".session-relay/plugins").exists())
        installer.setup(bundle, workspace, replace_entry=True)
        backups = list((workspace / ".session-relay/backups").glob("*.json"))
        self.assertEqual(backups[0].read_text(encoding="utf-8"), original)
        entry = json.loads(catalog_path.read_bytes())["plugins"][0]
        self.assertEqual(entry["policy"]["authentication"], "ON_INSTALL")
        self.assertTrue(entry["category"])

    def test_existing_workspace_policy_survives_version_change(self):
        bundle = self.bundle()
        workspace = self.root / "team"
        path = workspace / ".agents/plugins/marketplace.json"
        path.parent.mkdir(parents=True)
        entry = {"name": "session-relay", "category": "Development",
                 "policy": {"installation": "NOT_AVAILABLE", "authentication": "ON_USE"},
                 "source": {"source": "local", "path": "./old"}}
        path.write_text(json.dumps({"name": "team", "plugins": [entry]}), encoding="utf-8")
        installer.setup(bundle, workspace, replace_entry=True)
        current = json.loads(path.read_bytes())["plugins"][0]
        self.assertEqual(current["policy"], entry["policy"])
        self.assertEqual(current["category"], entry["category"])
        self.assertNotEqual(current["source"], entry["source"])

    def test_failed_catalog_write_leaves_verified_inactive_files_and_can_retry(self):
        bundle = self.bundle()
        workspace = self.root / "workspace"
        workspace.mkdir()
        with mock.patch.object(installer, "atomic_write", side_effect=OSError("fixture")):
            with self.assertRaises(OSError):
                installer.setup(bundle, workspace)
        self.assertFalse((workspace / ".agents/plugins/marketplace.json").exists())
        installer.setup(bundle, workspace)
        self.assertTrue((workspace / ".agents/plugins/marketplace.json").is_file())

    def test_workspace_cli_creates_local_source_without_queries(self):
        bundle = self.bundle()
        workspace = self.root / "workspace"
        workspace.mkdir()
        result = subprocess.run([sys.executable, str(bundle / "scripts/install.py"),
                                 "--bundle", str(bundle), "--workspace", str(workspace)],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "local-marketplace-ready-client-install-and-trust-required")
        self.assertFalse((workspace / ".session-relay/config.json").exists())

    def test_invalid_existing_catalog_is_preserved(self):
        bundle = self.bundle()
        workspace = self.root / "workspace"
        catalog = workspace / ".agents/plugins/marketplace.json"
        catalog.parent.mkdir(parents=True)
        for original in ("invalid", "[]", json.dumps({"name": "team", "plugins": ["invalid"]}),
                         json.dumps({"name": "team", "plugins": [{"name": "x"}, {"name": "x"}]})):
            catalog.write_text(original, encoding="utf-8")
            with self.assertRaises(core.RelayError):
                installer.setup(bundle, workspace)
            self.assertEqual(catalog.read_text(encoding="utf-8"), original)

    def test_open_is_explicit_and_targets_documented_local_plugin_page(self):
        bundle = self.bundle()
        workspace = self.root / "workspace & 中文"
        workspace.mkdir()
        arguments = ["install", "--bundle", str(bundle), "--workspace", str(workspace)]
        with mock.patch.object(production, "dispatch") as dispatch, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(arguments), 0)
            dispatch.assert_not_called()
            self.assertEqual(main([*arguments, "--open"]), 0)
            dispatch.assert_called_once()
        uri = urlparse(dispatch.call_args.args[0])
        self.assertEqual((uri.scheme, uri.netloc, uri.path), ("codex", "plugins", "/session-relay"))
        self.assertEqual(parse_qs(uri.query)["marketplacePath"], [str(workspace / ".agents/plugins/marketplace.json")])
        self.assertFalse(production.config(workspace)["desktop_auto_open"])

    def test_unavailable_plugin_review_keeps_local_install_usable(self):
        bundle = self.bundle()
        workspace = self.root / "workspace"
        workspace.mkdir()
        output = io.StringIO()
        with mock.patch.object(production, "dispatch", side_effect=core.RelayError("fixture")), contextlib.redirect_stdout(output):
            self.assertEqual(main(["install", "--bundle", str(bundle), "--workspace", str(workspace), "--open"]), 0)
        self.assertEqual(json.loads(output.getvalue())["desktop_review"], "manual-open-required")
        self.assertTrue((workspace / ".agents/plugins/marketplace.json").is_file())

    def packaged_hooks(self, workspace):
        installer.setup(self.bundle(), workspace)
        catalog = json.loads((workspace / ".agents/plugins/marketplace.json").read_text(encoding="utf-8"))
        installed = workspace / catalog["plugins"][0]["source"]["path"]
        configuration = json.loads((installed / "hooks/hooks.json").read_text(encoding="utf-8"))
        environment = os.environ.copy()
        environment["PLUGIN_ROOT"] = str(installed)
        environment["CLAUDE_PLUGIN_ROOT"] = str(installed)
        environment["CODEX_THREAD_ID"] = "local-fixture"
        environment.pop("SESSION_RELAY_STEP_LIMIT", None)
        def event(name, **fields):
            hook = configuration["hooks"][name][0]["hooks"][0]
            command = hook["commandWindows" if sys.platform == "win32" else "command"]
            arguments = shlex.split(command)
            arguments[0] = sys.executable
            payload = {"hook_event_name": name, "cwd": str(workspace), "session_id": "local-fixture", **fields}
            result = subprocess.run(arguments, input=json.dumps(payload), env=environment, cwd=workspace,
                                    capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            return json.loads(result.stdout)
        return installed, event, environment

    def test_packaged_resume_routes_first_model_completion_and_stop_to_the_selected_project(self):
        workspace = self.root / "workspace"
        workspace.mkdir()
        project = workspace / "session-relay"
        project.mkdir()
        installed, event, environment = self.packaged_hooks(workspace)
        production.configure(project, desktop_workspace=workspace, step_limit=2)
        document = "\n".join("## " + title + "\nVerified offline fixture." for title in core.SECTIONS)
        (project / "HANDOFF.md").write_text(document, encoding="utf-8")
        result = event("UserPromptSubmit", prompt="`阅读 session-relay/HANDOFF.md 继续执行`  ，附加问题？")
        self.assertIn(core.digest(document), result["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(event("PostModelRequest", request_id="first"), {})
        self.assertIn("hookSpecificOutput", event("PostToolUse", tool_use_id="second"))
        self.assertEqual(event("Stop")["decision"], "block")
        filename = core.digest(environment["CODEX_THREAD_ID"]) + ".json"
        self.assertFalse((workspace / ".session-relay" / filename).exists())
        state = core.load_json(project / ".session-relay" / filename, {})
        self.assertEqual((state["steps"], state["due_digest"]), (2, core.digest(document)))
        self.assertEqual(integrity.verify(installed)["version"], __version__)

    def test_packaged_bound_session_warns_at_95_then_accepts_five_section_handoff(self):
        workspace = self.root / "workspace"
        workspace.mkdir()
        project = workspace / "项目 & space"
        project.mkdir()
        installed, event, environment = self.packaged_hooks(workspace)
        production.configure(project, desktop_workspace=workspace, step_limit=95)
        def cli(*args):
            command = [sys.executable, "-X", "utf8", str(installed / "scripts/relay.py"),
                       "--project", str(project), *args]
            result = subprocess.run(command, env=environment, cwd=workspace, check=True,
                                    capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(result.stderr, "")
            return result.stdout
        filename = core.digest(environment["CODEX_THREAD_ID"]) + ".json"
        for root, steps in ((workspace, 10), (project, 84)):
            core.save_json(root / ".session-relay" / filename,
                           {"steps": steps, "seen": [], "due": False, "prompted": False})
        previous = (workspace / ".session-relay" / filename).read_bytes()
        self.assertTrue(json.loads(cli("configure", "--bind-current"))["current_session_bound"])
        self.assertEqual(json.loads(cli("status", "--current"))["effective_steps"], 94)
        notice = event("PostToolUse", tool_use_id="last")
        self.assertIn("HANDOFF.md", notice["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(event("PostToolUse", tool_use_id="last"), {})
        status = json.loads(cli("status", "--current"))
        self.assertEqual((status["counter"]["steps"], status["workspace_contribution"], status["effective_steps"]),
                         (85, 10, 95))
        self.assertEqual(status["trigger"], "step-limit")
        self.assertEqual(event("Stop")["decision"], "block")
        draft = project / "draft.md"
        content = "\n".join("## " + title + "\nOffline fixture result." for title in core.SECTIONS)
        draft.write_text(content, encoding="utf-8-sig")
        cli("write", "--input", str(draft))
        cli("validate", "--expected-digest", core.digest(content))
        self.assertEqual(core.handoff(project), content)
        self.assertEqual(event("Stop", stop_hook_active=True), {})
        self.assertEqual((workspace / ".session-relay" / filename).read_bytes(), previous)
        self.assertFalse((workspace / "HANDOFF.md").exists())
        self.assertEqual(integrity.verify(installed)["version"], __version__)

    def test_packaged_hook_lifecycle_uses_local_workspace_and_standard_outputs(self):
        workspace = self.root / "真实本地进程 & space"
        workspace.mkdir()
        installed, event, _ = self.packaged_hooks(workspace)
        production.configure(workspace, step_limit=1)
        self.assertEqual(event("PostModelRequest", request_id="one"), {})
        self.assertIn("additionalContext", event("PostToolUse", tool_use_id="two")["hookSpecificOutput"])
        self.assertEqual(event("Stop")["decision"], "block")
        (workspace / "HANDOFF.md").write_text("\n".join("## " + title + "\nVerified local fixture result.\n"
                                                            for title in core.SECTIONS), encoding="utf-8")
        self.assertEqual(event("Stop", stop_hook_active=True), {})
        self.assertEqual(event("Stop"), {})
        self.assertEqual(integrity.verify(installed)["version"], __version__)

    def test_source_hooks_are_registered_and_packaged_commands_support_both_roots(self):
        standard = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
        native = json.loads((ROOT / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
        hook_path = standard["extensions"]["com.openai"]["hooks"]
        self.assertEqual(hook_path, native["hooks"])
        self.assertTrue((ROOT / hook_path).is_file())
        bundle = self.bundle()
        configuration = json.loads((bundle / hook_path).read_text(encoding="utf-8"))
        self.assertEqual(set(configuration["hooks"]),
                         {"PreToolUse", "PostToolUse", "UserPromptSubmit", "PostModelRequest",
                          "Stop", "PreCompact", "SessionStart", "SessionEnd"})
        self.assertEqual(configuration["hooks"]["SessionStart"][0]["matcher"], "resume|compact")
        for group in configuration["hooks"]["SessionEnd"]:
            for command_hook in group["hooks"]:
                self.assertEqual(command_hook["timeout"], 3)
        hook = configuration["hooks"]["PreToolUse"][0]["hooks"][0]
        command = hook["commandWindows" if sys.platform == "win32" else "command"]
        arguments = shlex.split(command)
        arguments[0] = sys.executable
        for primary in (True, False):
            environment = os.environ.copy()
            environment.pop("CLAUDE_PLUGIN_ROOT", None)
            environment["PLUGIN_ROOT"] = str(bundle)
            if primary:
                environment["CLAUDE_PLUGIN_ROOT"] = str(bundle)
                environment["PLUGIN_ROOT"] = str(self.root / "nonexistent-fallback")
            payload = {"hook_event_name": "PreToolUse", "session_id": "root-fixture", "cwd": str(self.root)}
            result = subprocess.run(arguments, input=json.dumps(payload), env=environment, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), {})
            self.assertEqual(result.stderr, "")


class OfflineBoundaryTests(unittest.TestCase):
    def test_runtime_and_install_sources_have_no_network_dependencies(self):
        allowed = {"__future__", "argparse", "contextlib", "hashlib", "json", "os", "pathlib",
                   "re", "stat", "subprocess", "sys", "tempfile", "time", "urllib", "uuid",
                   "winreg", "fcntl", "msvcrt", "session_relay", "zipfile"}
        sources = list((ROOT / "src/session_relay").glob("*.py")) + list((ROOT / "scripts").glob("*.py"))
        for path in sources:
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    modules = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    modules = [node.module]
                else:
                    continue
                for module in modules:
                    self.assertIn(module.split(".")[0], allowed, str(path))
                    if path != ROOT / "scripts/install_online.py":
                        self.assertFalse(module == "urllib" or module.startswith(("urllib.request", "urllib.error")), str(path))
                    self.assertNotIn("install_online", module, str(path))
        self.assertFalse((ROOT / "src/session_relay/appserver.py").exists())

    def test_inherited_guard_blocks_socket_creation_and_codex_execution(self):
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(ROOT / "tests/offline_guard")
        checks = ("import socket; socket.socket()",
                  "import subprocess; subprocess.run(['codex', '--version'])")
        for code in checks:
            result = subprocess.run([sys.executable, "-c", code], env=environment, capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Offline test guard blocked", result.stderr)
