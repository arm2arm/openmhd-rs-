"""Audit live force records and show which corruptions the replay rejects."""
import gzip
from pathlib import Path
import json
import math
import unittest

from verify import DATA, DRIVER, LEVELS, METHODS, SOURCE, analyze, level, load_level, replay, sha


class LiveTest(unittest.TestCase):
    def test_archive(self):
        manifest = json.loads((DATA/"checks.json").read_bytes())
        self.assertEqual((manifest["source"], manifest["driver"]), (SOURCE, DRIVER))
        self.assertEqual(set(manifest["jobs"]), set(map(str, LEVELS)))
        for name, digest in manifest["files"].items():
            self.assertEqual(digest, sha((Path(__file__).parent/name).read_bytes()))
        self.assertEqual(set(manifest["files"]), {"PLAN.md", "verify.py", "forces.py"})
        jobs = set()
        for n in LEVELS:
            entry = manifest["jobs"][str(n)]
            self.assertEqual(set(entry["runs"]), set(METHODS))
            jobs.add(entry["gate"])
            for method, case in entry["runs"].items():
                jobs.add(case["job"])
                pairs = case["pairs"]
                jobs.add(pairs["job"])
                self.assertEqual(pairs["trace"], case["raw"])
                self.assertEqual(pairs["binary"], manifest["point_binary"])
                self.assertEqual(len(pairs["relative_rms"]), 2*n+1)
                self.assertTrue(all(math.isfinite(x) and x >= 0 for x in pairs["relative_rms"]))
                self.assertTrue(0 <= pairs["old_net"] <= 1e-10)
                self.assertTrue(0 <= pairs["new_net"] <= 1e-10)
                measured = manifest["measurements"]["results"][str(n)][method]
                self.assertAlmostEqual(pairs["relative_rms"][0], measured["force_error"], delta=1e-12)
                if method == "direct":
                    self.assertEqual(max(pairs["relative_rms"]), 0.0)
                data = (DATA/f"{method}-{n}.txt.gz").read_bytes()
                self.assertEqual(sha(data), case["sha256"])
                self.assertEqual(sha(gzip.decompress(data)), case["raw"])
        self.assertEqual(len(jobs), len(LEVELS)*(1+2*len(METHODS)))
        self.assertEqual(manifest["rollback"]["result"], ["ROLLBACK late 2 1", "UNCHANGED"])
        self.assertEqual(manifest["rollback"]["job"], 2207)
        self.assertEqual(manifest["release"]["passed"], 44)
        self.assertEqual(manifest["workspace"]["ignored"], 10)
        self.assertEqual(manifest["workspace"]["passed"], 912)

    def test_replay(self):
        wanted = json.loads((DATA/"checks.json").read_bytes())["measurements"]

        def compare(a, b):
            if isinstance(a, dict):
                self.assertEqual(set(a), set(b))
                for k, v in a.items():
                    compare(v, b[k])
            elif isinstance(a, list):
                self.assertEqual(len(a), len(b))
                for x, y in zip(a, b):
                    compare(x, y)
            elif isinstance(a, float):
                self.assertTrue(math.isclose(a, b, rel_tol=1e-11, abs_tol=1e-14), (a, b))
            else:
                self.assertEqual(a, b)

        compare(wanted, analyze(DATA))

    def test_require_all_methods(self):
        cases = load_level(DATA, 1)
        del cases["tsc32"]
        with self.assertRaisesRegex(ValueError, "incomplete force comparison"):
            level(cases, 1)

    def test_damaged_trace(self):
        trace = load_level(DATA, 1)["direct"]
        lines = trace.splitlines()
        for label, prefix, occurrence, column, value, reason in [
            ("clock", "SAMPLE 0 1 ", 0, 3, "0", "force clock"),
            ("contact", "HISTORY 8 ", 0, 6, "0", "contact audit"),
            ("pressure", "GAS 0 ", 0, -1, "0", "thermodynamics"),
            ("work", "WINDOW 0 ", 0, 6, "0.5", "recorded kick work"),
            ("particle", "PART 0 ", 1, 3, "0.2", "drift"),
            ("pair", "PART 0 ", 0, -1, "0", "nonreciprocal forcing"),
            ("momentum", "STATE 0 ", 1, -1, "0.75", "endpoint particles"),
            ("nonfinite", "GAS 0 ", 0, 2, "NaN", "invalid numeric row"),
            ("restart", "SAMPLE 1 1 ", 1, 3, "0", "restarted trajectory"),
        ]:
            with self.subTest(label=label):
                index = [i for i, line in enumerate(lines) if line.startswith(prefix)][occurrence]
                damaged = lines.copy()
                fields = damaged[index].split()
                self.assertNotEqual(fields[column], value)
                fields[column] = value
                damaged[index] = " ".join(fields)
                with self.assertRaisesRegex(ValueError, reason):
                    replay("\n".join(damaged), "direct", 1)


if __name__ == "__main__":
    unittest.main()
