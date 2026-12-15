"""Exercise release scheduling and fault handling without a running Slurm controller."""
import importlib.util
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("geometry", ROOT/"scripts/slurm_geometry_release.py")
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)


def outcome(name):
    return f"test {name} ... ok\ntest result: ok. 1 passed; 0 failed; 0 ignored; 4 filtered out\n"


class Release(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(folder.name)
        for file in ("source.zip", "release.py", "dynamic"):
            Path(file).write_bytes(b"fixture")
        release.write("inputs.json", dict(cases=release.CASES, revision="a"*40,
                      source=release.digest("source.zip"), launcher=release.digest("release.py")))
        self.pin = release.digest("inputs.json")

    def schedule(self):
        with patch.object(release.subprocess, "check_output",
                          side_effect=["80;cluster\n", "81\n", "82\n"]) as submit, \
                redirect_stdout(io.StringIO()):
            release.submit(self.pin, "now+1hour", 3, 79)
        return [call.args[0] for call in submit.call_args_list]

    def test_schedule(self):
        build, array, review = self.schedule()
        self.assertIn("--begin=now+1hour", build)
        self.assertIn("--dependency=afterok:79", build)
        self.assertIn("--array=0-9%3", array)
        self.assertIn("--cpus-per-task=1", array)
        self.assertIn("--dependency=afterok:80", array)
        self.assertIn("--dependency=afterok:81", review)
        for cmd in (build, array, review):
            self.assertIn("--kill-on-invalid-dep=yes", cmd)
            self.assertIn(self.pin, cmd[-1])
        with self.assertRaises(FileExistsError):
            self.schedule()

    def test_partial_submission_cannot_resubmit(self):
        with patch.object(release.subprocess, "check_output", side_effect=["80", OSError()]), \
                redirect_stdout(io.StringIO()), self.assertRaises(OSError):
            release.submit(self.pin, "now", 2, None)
        self.assertEqual(json.loads(Path("jobs.jsonl").read_text())["job"], 80)
        with self.assertRaises(FileExistsError):
            self.schedule()

    def test_unexpected_or_duplicate_test(self):
        rows = [f"{name}: test" for name in release.CASES]
        release.inventory("\n".join(reversed(rows)))
        for bad in (rows[:-1], rows+[rows[0]], rows[1:]+["unexpected: test"]):
            with self.assertRaises(ValueError):
                release.inventory("\n".join(bad))

    def test_no_submission_with_changed_input(self):
        Path("source.zip").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.schedule()
        self.assertFalse(Path("jobs.jsonl").exists())

    def archive(self):
        self.schedule()
        build = dict(inputs=self.pin, job=80, binary=release.digest("dynamic"))
        release.write("build.json", build)
        for i, name in enumerate(release.CASES):
            Path(name+".txt").write_text(outcome(name))
            release.write(name+".json", dict(case=name, index=i, job=100+i, build=build,
                          array=81, output=release.digest(name+".txt")))
        self.assertEqual(len(release.review(self.pin)["cases"]), 10)

    def test_corrupt_substituted_and_missing_records(self):
        self.archive()
        case = Path(release.CASES[0]+".json")
        record = release.read(case)
        for key, value in (("job", 101), ("index", 1), ("case", release.CASES[1]),
                           ("array", 82), ("output", "0"*64)):
            case.write_text(json.dumps({**record, key: value}))
            with self.assertRaises(ValueError):
                release.review(self.pin)
        case.unlink()
        with self.assertRaises(FileNotFoundError):
            release.review(self.pin)

    def test_false_success_with_matching_hash(self):
        self.archive()
        name, other = release.CASES[:2]
        case = Path(name+".json")
        for fake in (outcome(other), outcome(name)*2, "test result: ok. 0 passed; 0 failed;"):
            Path(name+".txt").write_text(fake)
            case.write_text(json.dumps(dict(release.read(case), output=release.digest(name+".txt"))))
            with self.assertRaisesRegex(ValueError, "wrong release test"):
                release.review(self.pin)

    def test_changed_binary_or_job(self):
        self.archive()
        with patch.dict(os.environ, SLURM_JOB_ID="999"), self.assertRaises(ValueError):
            release.review(self.pin, scheduled=True)
        Path("dynamic").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            release.review(self.pin)


if __name__ == "__main__":
    unittest.main()
