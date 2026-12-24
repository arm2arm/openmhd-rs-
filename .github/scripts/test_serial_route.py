import os
import re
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
            ".github/workflows/ci.yml", ".github/scripts/serial_route.py", "Cargo.lock",
            "rust-toolchain.toml", "unknown.md", "README.md\nprompt.md", "docs/CI_SPEEDUP.md ",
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
        jobs = [{"name": name, "conclusion": "success", "steps": [
            {"name": step, "conclusion": "success"} for step in sorted(steps)
        ]} for name, steps in serial_route.RUST_STEPS.items()]

        def baseline(jobs):
            with patch("serial_route.actions_get", side_effect=[{"workflow_runs": [run]}, {"jobs": jobs}]) as get:
                result = serial_route.green_baseline(BASE, REPO)
                self.assertEqual(get.call_args.args, ("runs/7/attempts/3/jobs?per_page=100",))
            return result

        self.assertEqual(baseline(jobs), (7, 3))
        for job in jobs:
            with self.subTest(missing=job["name"]):
                self.assertIsNone(baseline([other for other in jobs if other is not job]))
            for item in (job, *job["steps"]):
                for result in ("skipped", "failure", "cancelled"):
                    with self.subTest(job=job["name"], item=item["name"], result=result), \
                            patch.dict(item, conclusion=result):
                        self.assertIsNone(baseline(jobs))
        for field, value in (("event", "pull_request"), ("head_branch", "feature"), ("head_sha", "2" * 40)):
            with self.subTest(field=field), patch(
                "serial_route.actions_get", return_value={"workflow_runs": [dict(run, **{field: value})]}
            ) as get:
                self.assertIsNone(serial_route.green_baseline(BASE, REPO))
                get.assert_called_once()


class SerialWorkflowTest(unittest.TestCase):
    """Keep the routed step names in sync with the authenticated baseline."""

    GUARD = "if: steps.route.outputs.docs_only != 'true'"

    def setUp(self):
        workflow = Path(__file__).resolve().parents[1] / "workflows/ci.yml"
        self.source = workflow.read_text(encoding="utf-8")
        # Match the checked-in block style without a YAML package on the runner.
        head, *jobs = re.split(r"\n  (?=[a-z]+:\n    )", self.source.split("\njobs:", 1)[1])
        self.assertEqual(head, "")
        self.jobs = {}
        for job in jobs:
            name, body = job.split(":\n", 1)
            header, *steps = body.split("\n      - ")
            header, first = header.split("    steps:", 1) if "    steps:" in header else (header, "")
            self.assertEqual(first, "")
            self.jobs[name] = header, [
                tuple(line.strip() for line in block.strip().splitlines()) for block in steps
            ]

    def test_read_only_checkout_and_unconditional_gates(self):
        self.assertIn("\npermissions:\n  actions: read\n  contents: read\n", self.source)
        self.assertEqual(self.source.count("permissions:"), 1)
        self.assertNotIn("continue-on-error:", self.source)
        self.assertEqual(list(self.jobs), ["archives", "replays", "lint", "tests", "check"])
        checkout = ("uses: actions/checkout@v4", "with:", "fetch-depth: 2", "persist-credentials: false")
        for name in ("archives", "replays", "lint", "tests"):
            self.assertEqual(self.jobs[name][1][0], checkout)
        header, steps = self.jobs["archives"]
        self.assertNotIn("if:", header)
        self.assertFalse([step for step in steps if any(line.startswith("if:") for line in step)])
        for gate in ("-m unittest discover -s .github/scripts", "scripts/check_m0_spec.py",
                     "scripts/check_reference_packet.py", "benchmarks/m2/c03/check_freeze.py"):
            self.assertIn((f"run: python3 {gate}",), steps)

    def test_required_check_needs_every_job(self):
        header, steps = self.jobs["check"]
        self.assertEqual(header.split("\n"), [
            "    if: always()", "    needs: [archives, replays, lint, tests]", "    runs-on: ubuntu-latest", "",
        ])
        self.assertEqual(steps, [(
            "name: Require every job", "env:",
            "RESULTS: ${{ needs.archives.result }} ${{ needs.replays.result }} ${{ needs.lint.result }} ${{ needs.tests.result }}",
            'run: test "$RESULTS" = "success success success success"',
        )])

    def rust(self, job):
        steps = self.jobs[job][1]
        route = next(i for i, step in enumerate(steps) if "id: route" in step)
        self.assertEqual(steps[route][-1], "run: python3 .github/scripts/serial_route.py")
        self.assertEqual(route, 1)
        self.assertTrue(all(self.GUARD in step for step in steps[route + 1:]))
        return steps[route + 1:]

    def test_lint_route(self):
        install, *rest = self.rust("lint")
        self.assertEqual(install, (
            "name: Install pinned Rust toolchain", self.GUARD,
            "run: rustup toolchain install 1.101.0 --profile minimal --component rustfmt --component clippy",
        ))
        names = {"Run " + step[-1].removeprefix("run: ") for step in rest}
        self.assertEqual(names | {serial_route.TOOLCHAIN}, serial_route.RUST_STEPS["lint"])

    def test_shards_partition_the_workspace_tests(self):
        install, select = self.rust("tests")
        self.assertEqual(install[0], f"name: {serial_route.TOOLCHAIN}")
        self.assertEqual(select, (
            "name: Run the selected tests", self.GUARD, "env:", "CARGO_PROFILE_TEST_OPT_LEVEL: '1'",
            "CARGO_PROFILE_TEST_DEBUG: 'line-tables-only'", "CARGO_PROFILE_TEST_DEBUG_ASSERTIONS: 'true'",
            "CARGO_PROFILE_TEST_OVERFLOW_CHECKS: 'true'", "CARGO_PROFILE_TEST_INCREMENTAL: 'false'",
            "SELECT: ${{ matrix.select }}", "run: set -f; cargo test --locked $SELECT",
        ))
        shards = dict(re.findall(r"- shard: (\S+)\n +select: (.+)", self.source))
        self.assertEqual(tuple(shards), serial_route.SHARDS)
        # Without a name GitHub lists every matrix value and no base could match.
        self.assertIn("\n    name: tests (${{ matrix.shard }})\n", self.source)
        self.assertEqual(shards["workspace"], "--workspace --exclude mhd-vector-pot")
        self.assertEqual(shards["potential-programs"], "-p mhd-vector-pot --bins --test *")
        # One filter kept in one shard and skipped in the other.
        kept = shards["potential-local-steps"].removeprefix("-p mhd-vector-pot --lib -- ")
        self.assertEqual(shards["potential-library"], f"-p mhd-vector-pot --lib -- --skip {kept}")


if __name__ == "__main__":
    unittest.main()
