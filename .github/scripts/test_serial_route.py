import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import serial_route


REPO = "arm2arm/openmhd-rs-"
BASE = "1" * 40
MOVIE = "docs/images/rotating_voronoi_disk/rotating-voronoi-disk.mp4"


class RouteTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        git = serial_route.git
        self.git = lambda *args: git("-C", str(self.root), *args)
        local_git = patch("serial_route.git", side_effect=self.git)
        local_git.start()
        self.addCleanup(local_git.stop)
        baseline = patch("serial_route.green_baseline", return_value=(7, 1))
        self.baseline = baseline.start()
        self.addCleanup(baseline.stop)
        self.git("init", "-q")
        self.git("config", "user.name", "CI routing test")
        self.git("config", "user.email", "ci@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "core.fileMode", "true")
        self.git("config", "diff.renames", "true")
        self.write("README.md", "Before")
        self.write("prompt.md", "Before")
        self.write("apps/openmhd/src/main.rs", "Before")
        self.git("add", ".")
        self.git("commit", "-qm", "Base")
        self.base = self.git("rev-parse", "HEAD").decode().strip()

    def write(self, path, contents="After"):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(contents)

    def merge(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "Head", "--allow-empty")
        head = self.git("rev-parse", "HEAD").decode().strip()
        tree = self.git("rev-parse", "HEAD^{tree}").decode().strip()
        self.merge_sha = self.git("commit-tree", tree, "-p", self.base, "-p", head, "-m", "Merge").decode().strip()
        self.git("checkout", "-q", "--detach", self.merge_sha)
        self.event = {"pull_request": {
            "base": {"ref": "main", "sha": self.base, "repo": {"full_name": REPO}},
            "head": {"sha": head},
        }}

    def docs_only(self):
        return serial_route.select_route("pull_request", self.event, REPO, self.merge_sha)[0]

    def test_movie_pr(self):
        for path in ("README.md", "prompt.md", "docs/galaxy/ROTATING_VORONOI_DISK_MOVIES.md", MOVIE):
            self.write(path)
        self.merge()
        self.assertTrue(self.docs_only())
        self.baseline.assert_called_once_with(self.base, REPO)

    def test_code_and_unlisted_inputs(self):
        for path in (
            "apps/openmhd/src/main.rs", "docs/galaxy/fixtures/geometry3_analytic_v1.json",
            "docs/galaxy/MESH_3D_SPEC.md", "benchmarks/m2/c03/freeze_v1.json",
            ".github/workflows/ci.yml", "Cargo.lock", "rust-toolchain.toml", "unknown.md",
            "docs/images/rotating_voronoi_disk/subdirectory/another.mp4",
        ):
            with self.subTest(path=path):
                self.git("reset", "--hard", self.base)
                self.write(path)
                self.merge()
                self.assertFalse(self.docs_only())
        self.baseline.assert_not_called()

    def test_mixed(self):
        self.write(MOVIE)
        self.write("apps/openmhd/src/main.rs")
        self.merge()
        self.assertFalse(self.docs_only())

    def test_rename_into_allowlist(self):
        (self.root / "docs").mkdir()
        self.git("mv", "apps/openmhd/src/main.rs", "docs/CI_SPEEDUP.md")
        self.merge()
        self.assertFalse(self.docs_only())

    def test_rename_out_of_allowlist(self):
        self.git("mv", "README.md", "unknown.md")
        self.merge()
        self.assertFalse(self.docs_only())

    def test_deletion(self):
        (self.root / "README.md").unlink()
        self.merge()
        self.assertFalse(self.docs_only())

    def test_executable_bit(self):
        (self.root / "README.md").chmod(0o755)
        self.merge()
        self.assertFalse(self.docs_only())

    def test_symlink(self):
        (self.root / "README.md").unlink()
        os.symlink("prompt.md", self.root / "README.md")
        self.merge()
        self.assertFalse(self.docs_only())

    def test_unverified_diff(self):
        self.write("README.md")
        self.merge()
        with patch("serial_route.git", side_effect=subprocess.CalledProcessError(1, "git")):
            self.assertFalse(self.docs_only())
        self.event["pull_request"]["base"]["sha"] = BASE
        self.assertFalse(self.docs_only())
        self.baseline.assert_not_called()

    def test_empty_or_malformed_diff(self):
        self.merge()
        self.assertFalse(self.docs_only())
        self.assertFalse(serial_route.docs_diff(b":100644 100644 invalid hashes M\0README.md\0"))

    def test_main_and_manual(self):
        for name in ("push", "workflow_dispatch"):
            with self.subTest(event=name):
                self.assertFalse(serial_route.select_route(name, {}, REPO, BASE)[0])
        self.baseline.assert_not_called()

    def test_unverified_baseline(self):
        self.write("README.md")
        self.merge()
        self.baseline.return_value = None
        self.assertFalse(self.docs_only())
        self.baseline.side_effect = TimeoutError
        self.assertFalse(self.docs_only())


class BaselineTest(unittest.TestCase):
    def test_trusted_full_attempt(self):
        run = {
            "event": "push", "head_branch": "main", "head_sha": BASE, "conclusion": "success",
            "path": ".github/workflows/ci.yml", "head_repository": {"full_name": REPO},
            "id": 7, "run_attempt": 3,
        }
        steps = [{"name": name, "conclusion": "success"} for name in serial_route.RUST_STEPS]
        job = {"name": "check", "conclusion": "success", "steps": steps}
        with patch("serial_route.actions_get", side_effect=[{"workflow_runs": [run]}, {"jobs": [job]}]) as get:
            self.assertEqual(serial_route.green_baseline(BASE, REPO), (7, 3))
            self.assertEqual(get.call_args.args, ("runs/7/attempts/3/jobs",))
        steps[0]["conclusion"] = "skipped"
        with patch("serial_route.actions_get", side_effect=[{"workflow_runs": [run]}, {"jobs": [job]}]):
            self.assertIsNone(serial_route.green_baseline(BASE, REPO))
        for field, value in (("event", "pull_request"), ("head_branch", "feature"), ("head_sha", "2" * 40)):
            with self.subTest(field=field), patch(
                "serial_route.actions_get", return_value={"workflow_runs": [dict(run, **{field: value})]}
            ) as get:
                self.assertIsNone(serial_route.green_baseline(BASE, REPO))
                get.assert_called_once()
