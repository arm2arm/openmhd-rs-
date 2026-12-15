"""Replay the clock, sweep ownership, conserved state and pending restart."""
import gzip
import json
from pathlib import Path
import unittest

from dyadic import SOURCE, sha, summarize

HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_dyadic_sweeps").resolve() / SOURCE[:10]
RUNNER = "997472c4b588f6b8719e37b2b88f9a708e95e33db421753a9525106e2d32615c"


class DyadicSweeps(unittest.TestCase):
    def setUp(self):
        raw = DATA/"runs.json.gz"
        self.assertEqual(sha(raw), "c9f45d905b2ac8cf0266eec0c042610a600c2f346f2b8f714d8ec0227f01d5d4")
        self.jobs = json.loads(gzip.decompress(raw.read_bytes()))

    def review(self):
        return summarize(self.jobs, RUNNER)

    def test_exact_profiles_and_native_reload(self):
        expected = DATA/"summary.json"
        self.assertEqual(sha(expected), "46c51a99fb35bbb4679fb0030848df27eb8af0e4f0598d49983ebb8934fdf81e")
        result = self.review()
        self.assertEqual(result, json.loads(expected.read_bytes()))
        self.assertEqual({j["job"] for j in self.jobs.values()}, set(range(4413, 4419)))
        self.assertEqual(result["restart"]["restart"]["pending"], 32)
        self.assertEqual(result["small"]["incident"]["swept"], 16*1536)
        self.assertEqual(result["irregular"]["incident"]["swept"], 16*537)
        self.assertEqual(result["prefix"]["prefix"]["swept"] + result["restart"]["restart"]["swept"],
                         result["irregular"]["incident"]["swept"])
        for case in ("small", "irregular"):
            part = result[case]["incident"]
            self.assertLess(max(part["retained"]), part["swept"])
            self.assertGreater(part["sweep_ns"], 0)

    def first(self, case="irregular", tag="incident"):
        return self.jobs[case]["runs"][tag]["reports"][0]

    def test_missing_or_doubled_producer(self):
        lines = self.first()["diagnostics"]
        i = next(i for i, s in enumerate(lines) if s.startswith("SWEEPS 0 1 "))
        original = lines[i].split()
        for delta in (-1, 1):
            row = original.copy()
            row[4] = str(int(row[4])+delta)
            lines[i] = " ".join(row)
            with self.subTest(delta=delta), self.assertRaisesRegex(ValueError, "producer coverage"):
                self.review()

    def test_stale_step(self):
        lines = self.first("small")["diagnostics"]
        i = next(i for i, s in enumerate(lines) if s.startswith("SWEEPS 0 2 "))
        lines[i] = lines[i].replace("SWEEPS 0 2 ", "SWEEPS 0 1 ")
        with self.assertRaisesRegex(ValueError, "sweep step"):
            self.review()

    def test_missing_restart_sweep(self):
        lines = self.first("restart", "restart")["diagnostics"]
        lines.pop(next(i for i, s in enumerate(lines) if s.startswith("SWEEPS ")))
        with self.assertRaisesRegex(ValueError, "sweep clock"):
            self.review()

    def test_stale_parent_and_changed_checkpoint(self):
        restart = self.jobs["restart"]
        parent = restart["prefix"]
        restart["prefix"] = self.jobs["gas"]["job"]
        with self.assertRaisesRegex(ValueError, "restart parent"):
            self.review()
        restart["prefix"] = parent
        restart["runs"]["restart"]["checkpoint"] = "0"*64
        with self.assertRaisesRegex(ValueError, "native digest"):
            self.review()

    def test_consistent_wrong_history(self):
        # A bad flux could corrupt all ranks in exactly the same way.
        for report in self.jobs["irregular"]["runs"]["incident"]["reports"]:
            words = report["trace"][0].split()
            words[14] = "0.91"
            report["trace"][0] = " ".join(words)
        with self.assertRaisesRegex(ValueError, "different serial trace"):
            self.review()

    def test_changed_divergence(self):
        lines = self.first("small")["diagnostics"]
        i = next(i for i, s in enumerate(lines) if s.startswith("DIVB "))
        words = lines[i].split()
        words[5] = "0.125"
        lines[i] = " ".join(words)
        with self.assertRaisesRegex(ValueError, "rank differences"):
            self.review()

    def test_duplicated_run(self):
        self.jobs["small"]["job"] = self.jobs["irregular"]["job"]
        with self.assertRaisesRegex(ValueError, "job coverage"):
            self.review()


if __name__ == "__main__":
    unittest.main()
