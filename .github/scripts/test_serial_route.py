import json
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
DISK = "docs/images/rotating_voronoi_disk/"
MOVIE = DISK + "rotating-voronoi-disk.mp4"
PR_548 = (
    "README.md", "prompt.md",
    "docs/images/orszag_tang_vortex/Orszag-Tang-4K.mp4",
    "docs/images/orszag_tang_vortex/Orszag-Tang-poster.jpg",
)
PR_101 = (
    "README.md", "prompt.md", "docs/galaxy/ROTATING_VORONOI_DISK_MOVIES.md",
    *(DISK + name + "-voronoi-disk." + ext for name in
      ("exponential-15k", "exponential", "heated", "pulsing", "rotating") for ext in ("jpg", "mp4")),
)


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

    def test_presentation_merges(self):
        for paths in (
            PR_548, PR_101,
            ("docs/ISSUE_BACKLOG.md", "docs/ROADMAP.md", "docs/OVERVIEW.md"),
            ("docs/guides/getting_started/First-run.md",),
            ("docs/images/Next_Example/4K/Run_2.mp4", "docs/images/Next_Example/posters/Run_2.jpeg",
             "docs/images/Next_Example/posters/Run_2-poster.png", "docs/galaxy/NEXT_EXAMPLE_MOVIE.md"),
        ):
            with self.subTest(paths=paths):
                self.git("reset", "--hard", self.base)
                self.baseline.reset_mock()
                for path in paths:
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
            "Cargo.toml", "scripts/check_m0_spec.py", "tests/reference/README.md",
            "benchmarks/README.md", "benchmarks/m2/c03/FREEZE.md", "docs/galaxy/M2C_GATE_STATUS.md",
            "docs/PAPER_IMPLEMENTATION_SPEC.md", "docs/REANA.md", "docs/DEPENDENCIES.md",
            "docs/NUMERICS.md", "docs/VALIDATION.md", "docs/KNOWLEDGE_GRAPH.md",
            "docs/galaxy/results/README.md", "docs/galaxy/fixtures/README.md", "docs/paper/README.md",
            "docs/images/geometry3_actual_20261123/case0048/bridge.py",
            "docs/images/c03_recovery_20261212/drift/planes.npz", "docs/images/foo/provenance.json",
            "docs/images/nbody_merger_100/merger.mp4", "docs/images/stellar-winds/flows.mp4",
            "docs/images/knowledge_graph/knowledge_graph_evolution.mp4",
            "docs/images/m1_completion/alfven_snapshot.png", "docs/images/movie/.hidden.jpg",
            "docs/images/movie/fake.py.mp4", "docs/images/movie/unsafe.svg", "docs/images/movie/film.mp4 ",
            "docs/images/movie/a\nb.jpg", "docs/images/movie/clip.MP4", "docs/guides/run.py.md",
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

    def test_incomplete_or_dubious_raw_records(self):
        record = b":000000 100644 " + b"0"*40 + b" " + b"1"*40 + b" A\0README.md\0"
        self.assertTrue(serial_route.docs_diff(record))
        for bad in (record[:-1], record + record, record + b"truncated\0",
                    record.replace(b"1"*40, b"0"*40), record.replace(b"A\0", b"M\0"),
                    record.replace(b"README.md", b"docs/images/../film.mp4"),
                    record.replace(b"README.md", b"docs/images//film.jpg"),
                    record.replace(b"README.md", b"docs/images/a/film\xff.jpg"),
                    record.replace(b"README.md", b"docs/images/a/b\\film.jpg")):
            with self.subTest(bad=bad):
                self.assertFalse(serial_route.docs_diff(bad))

    def test_wrong_checkout_or_target(self):
        self.write(MOVIE)
        self.merge()
        pr = self.event["pull_request"]
        for obj, change in ((pr["base"], dict(ref="feature")), (pr["head"], dict(sha=BASE)),
                            (pr["base"]["repo"], dict(full_name="another/repo"))):
            with patch.dict(obj, **change):
                self.assertFalse(self.docs_only())
        self.git("checkout", "-q", "--detach", self.base)
        self.assertFalse(self.docs_only())
        self.baseline.assert_not_called()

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

    def test_unexpected_router_error_writes_full(self):
        self.write("README.md")
        self.merge()
        self.baseline.side_effect = RuntimeError
        event = self.root / "event"
        event.write_text(json.dumps(self.event))
        output = self.root / "output"
        with patch.dict(os.environ, GITHUB_EVENT_NAME="pull_request", GITHUB_EVENT_PATH=str(event),
                        GITHUB_REPOSITORY=REPO, GITHUB_SHA=self.merge_sha,
                        GITHUB_OUTPUT=str(output), GITHUB_STEP_SUMMARY=str(self.root / "summary")), \
                patch("builtins.print"):
            serial_route.main()
        self.assertEqual(output.read_text(), "docs_only=false\n")


class BaselineTest(unittest.TestCase):
    def test_trusted_full_attempt(self):
        run = {
            "event": "push", "head_branch": "main", "head_sha": BASE, "conclusion": "success",
            "path": ".github/workflows/ci.yml", "head_repository": {"full_name": REPO},
            "id": 7, "run_attempt": 3,
        }
        required = {**serial_route.FULL_STEPS, "route": serial_route.GATES}
        jobs = [{"name": name, "run_id": 7, "run_attempt": 3, "head_sha": BASE,
                 "conclusion": "success", "steps": [
            {"name": step, "conclusion": "success"} for step in sorted(steps)
        ]} for name, steps in required.items()]

        def baseline(jobs, extra=0):
            page = {"jobs": jobs, "total_count": len(jobs) + extra}
            with patch("serial_route.actions_get", side_effect=[{"workflow_runs": [run]}, page]) as get:
                result = serial_route.green_baseline(BASE, REPO)
                self.assertEqual(get.call_args.args, ("runs/7/attempts/3/jobs?per_page=100",))
            return result

        self.assertEqual(baseline(jobs), (7, 3))
        self.assertIsNone(baseline(jobs, extra=1))
        self.assertIsNone(baseline(jobs + jobs[:1]))
        for field, value in (("run_id", 8), ("run_attempt", 2), ("head_sha", "2" * 40)):
            with patch.dict(jobs[0], **{field: value}):
                self.assertIsNone(baseline(jobs))
        # The actual #548 base ran the same gates in archives.
        legacy = [dict(job, steps=job["steps"] + jobs[-1]["steps"]) if job["name"] == "archives"
                  else job for job in jobs[:-1]]
        self.assertEqual(baseline(legacy), (7, 3))
        for job in jobs:
            with self.subTest(missing=job["name"]):
                self.assertIsNone(baseline([other for other in jobs if other is not job]))
            for item in (job, *job["steps"]):
                for result in ("skipped", "failure", "cancelled"):
                    with self.subTest(job=job["name"], item=item["name"], result=result), \
                            patch.dict(item, conclusion=result):
                        self.assertIsNone(baseline(jobs))
        for field, value in (("event", "pull_request"), ("head_branch", "feature"), ("head_sha", "2" * 40),
                             ("path", ".github/workflows/other.yml"), ("conclusion", "failure"),
                             ("head_repository", {"full_name": "other/repo"})):
            with self.subTest(field=field), patch(
                "serial_route.actions_get", return_value={"workflow_runs": [dict(run, **{field: value})]}
            ) as get:
                self.assertIsNone(serial_route.green_baseline(BASE, REPO))
                get.assert_called_once()


class SerialWorkflowTest(unittest.TestCase):
    """Keep the routed step names in sync with the authenticated baseline."""

    HEAVY = ("archives", "replays", "lint", "tests")
    GUARD = "!cancelled() && (needs.route.result != 'success' || needs.route.outputs.docs_only != 'true')"

    def setUp(self):
        workflow = Path(__file__).resolve().parents[1] / "workflows/ci.yml"
        self.source = workflow.read_text(encoding="utf-8")
        # Match the checked-in block style without a YAML package on the runner.
        self.source = re.sub(r"^ +#.*\n", "", self.source, flags=re.MULTILINE)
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
        self.assertEqual(list(self.jobs), ["route", *self.HEAVY, "check"])
        self.assertIn("  push:\n    branches: [main]\n  pull_request:\n  workflow_dispatch:", self.source)
        self.assertNotIn("paths", self.source.split("concurrency:")[0])
        checkout = ("uses: actions/checkout@v4", "with:", "fetch-depth: 2", "persist-credentials: false")
        header, steps = self.jobs["route"]
        self.assertNotIn("if:", header)
        self.assertIn("docs_only: ${{ steps.route.outputs.docs_only }}", header)
        self.assertEqual(steps[0][:4], checkout)
        self.assertIn("sparse-checkout: |", steps[0])
        self.assertIn(("run: python3 -m unittest discover -s .github/scripts -p test_serial_route.py",), steps)
        self.assertEqual(steps[-1], (
            "name: Select serial check route", "id: route", "env:", "GH_TOKEN: ${{ github.token }}",
            "run: python3 .github/scripts/serial_route.py",
        ))
        self.assertEqual(self.source.count("run: python3 .github/scripts/serial_route.py"), 1)
        for gate in ("scripts/check_m0_spec.py", "scripts/check_reference_packet.py",
                     "benchmarks/m2/c03/check_freeze.py"):
            self.assertIn((f"run: python3 {gate}",), steps)
            self.assertIn(f"Run python3 {gate}", serial_route.GATES)
        for name in self.HEAVY:
            self.assertEqual(self.jobs[name][1][0], checkout)
        for name in ("route", *self.HEAVY):
            self.assertFalse([line for step in self.jobs[name][1] for line in step if line.startswith("if:")])
        for name in ("archives", "replays"):
            for label in serial_route.FULL_STEPS[name]:
                line = "run: " + label[4:] if label.startswith("Run ") else "name: " + label
                self.assertIn(line, [step[0] for step in self.jobs[name][1]])

    def test_expensive_jobs_guarded_before_checkout(self):
        for name in self.HEAVY:
            header, steps = self.jobs[name]
            self.assertIn("    needs: route\n", header)
            self.assertIn(f'    if: "{self.GUARD}"\n', header)
            self.assertGreater(len(steps), 1)
        heavy = "\n".join(line for name in self.HEAVY for step in self.jobs[name][1] for line in step)
        for command in ("cargo build", "cargo clippy", "cargo test --locked", "pip install",
                        "benchmarks/replay_archives.py", "benchmarks/replay_tables.py"):
            self.assertIn(command, heavy)
            for name in ("route", "check"):
                self.assertNotIn(command, str(self.jobs[name]))

    def test_required_check_needs_every_job(self):
        header, steps = self.jobs["check"]
        self.assertEqual(header.split("\n"), [
            "    if: always()", "    needs: [route, archives, replays, lint, tests]", "    runs-on: ubuntu-latest", "",
        ])
        step, = steps
        self.assertEqual(step[:6], (
            "name: Require every job", "env:", "ROUTE: ${{ needs.route.result }}",
            "DOCS_ONLY: ${{ needs.route.outputs.docs_only }}",
            "RESULTS: ${{ needs.archives.result }} ${{ needs.replays.result }} ${{ needs.lint.result }} ${{ needs.tests.result }}",
            "run: |",
        ))
        # Execute the actual aggregate with the runner's fail-on-error shell.
        def passes(route, docs, results):
            env = dict(os.environ, ROUTE=route, DOCS_ONLY=docs, RESULTS=" ".join(results))
            return subprocess.run(["bash", "-e", "-c", "\n".join(step[6:])], env=env).returncode == 0

        for docs, expected in (("true", "skipped"), ("false", "success"), ("", "success")):
            good = [expected] * len(self.HEAVY)
            self.assertTrue(passes("success", docs, good))
            for bad in ("cancelled", "failure", "skipped", ""):
                self.assertFalse(passes(bad, docs, good))
            for i, job in enumerate(self.HEAVY):
                for result in ("cancelled", "failure", "skipped", "success"):
                    with self.subTest(docs=docs, job=job, result=result):
                        changed = good.copy()
                        changed[i] = result
                        self.assertEqual(passes("success", docs, changed), result == expected)

    def test_lint_route(self):
        install, *rest = self.jobs["lint"][1][1:]
        self.assertEqual(install, (
            "name: Install pinned Rust toolchain",
            "run: rustup toolchain install 1.101.0 --profile minimal --component rustfmt --component clippy",
        ))
        names = {"Run " + step[-1].removeprefix("run: ") for step in rest}
        self.assertEqual(names | {serial_route.TOOLCHAIN}, serial_route.FULL_STEPS["lint"])

    def test_shards_partition_the_workspace_tests(self):
        install, select = self.jobs["tests"][1][1:]
        self.assertEqual(install[0], f"name: {serial_route.TOOLCHAIN}")
        self.assertEqual(select, (
            "name: Run the selected tests", "env:", "CARGO_PROFILE_TEST_OPT_LEVEL: '1'",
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
