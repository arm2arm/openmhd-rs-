"""Exercise the two-node launch protocol without contacting a scheduler."""
from collections import Counter
import json
from pathlib import Path
import shlex
import tempfile
import unittest

from slurm import CASES, SOURCE, jobs, release, sha


class SchedulingTests(unittest.TestCase):
    def test_paired_jobs_and_shell_arguments(self):
        calls = []

        def fake(cmd):
            calls.append(cmd)
            return f"{len(calls)};test-cluster"

        binary, root = Path("release binary"), Path("test data")
        chain = list(jobs(("node-a", "node-b"), binary, "checksum", root, fake))
        self.assertEqual(len(chain), 48)
        counts = Counter()
        for i, ((key, job, after), cmd) in enumerate(zip(chain, calls, strict=True)):
            self.assertEqual(int(job), i+1)
            case = CASES[i//2]
            level = i % 2+1
            self.assertEqual(key, f"{case}-{level}")
            self.assertIn("--cpus-per-task=4", cmd)
            self.assertIn("--mem=8G", cmd)
            node, = [s for s in cmd if s.startswith("--nodelist=")]
            counts[node, level] += 1
            args = shlex.split(cmd[-1])
            self.assertEqual(args[-6:], ["run", str(binary), "checksum", str(root), case, str(level)])
            if level == 1:
                self.assertIsNone(after)
                self.assertFalse(any(s.startswith("--dependency") for s in cmd))
            else:
                self.assertEqual(after, str(i))
                self.assertIn("--dependency=afterok:"+after, cmd)
                self.assertIn("--kill-on-invalid-dep=yes", cmd)
                self.assertIn(node, calls[i-1])
        self.assertEqual(len(counts), 4)
        self.assertEqual(set(counts.values()), {12})

    def test_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "distinct"):
            list(jobs(("a", "a"), Path("exe"), "hash", Path("results"), lambda c: "1"))
        with self.assertRaisesRegex(ValueError, "job ID"):
            list(jobs(("a", "b"), Path("exe"), "hash", Path("results"), lambda c: ""))
        with tempfile.TemporaryDirectory() as d:
            driver, manifest = Path(d)/"binary", Path(d)/"build.json"
            driver.write_bytes(b"fixture")
            record = dict(source=SOURCE, binary_sha256=sha(driver.read_bytes()), passed=True)
            manifest.write_text(json.dumps(record))
            self.assertEqual(release(driver, manifest), record["binary_sha256"])
            for edit in (dict(source="wrong"), dict(binary_sha256="changed"), dict(passed=False)):
                manifest.write_text(json.dumps({**record, **edit}))
                with self.assertRaisesRegex(ValueError, "release"):
                    release(driver, manifest)


if __name__ == "__main__":
    unittest.main()
