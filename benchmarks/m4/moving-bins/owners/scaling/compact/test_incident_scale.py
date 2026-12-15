"""Replay the three matched comparisons at each 16-core layout."""
import gzip
import json
from pathlib import Path
import unittest

from incident_scale import LAYOUTS, SUPPORT_SOURCE, order, sha
from review_incident_scale import summarize

HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_incident_scaling").resolve() / SUPPORT_SOURCE[:10]
RUNNER = "e8f00d9b0e52741215f81e64ede2ed5ddb73447ab5caf76cf7aca8bd95cbc9d6"
INPUTS = "28b7b816fe77eddc23e6c1255b5a4429f2970709e5343eb6fc156b006df25d0a"


class IncidentScaling(unittest.TestCase):
    def setUp(self):
        raw = DATA/"runs.json.gz"
        self.assertEqual(sha(raw), "40dbf718bfca456fd41c11a08c6c2b175cbf63ec7afd46b3ba820a69b6746ed5")
        self.runs = json.loads(gzip.decompress(raw.read_bytes()))

    def review(self):
        return summarize(self.runs, RUNNER, INPUTS)

    def test_matched_histories(self):
        expected = DATA/"summary.json"
        self.assertEqual(sha(expected), "677620f0f147c37f46dec743668d0df98ca97d1f67383365413ab8c87393a39e")
        result = self.review()
        self.assertEqual(result, json.loads(expected.read_bytes()))
        self.assertEqual({j["job"] for j in self.runs.values()}, set(range(4555, 4568)))
        for layout in LAYOUTS:
            group = result[layout]
            self.assertEqual(len(group["pairs"]), 3)
            self.assertEqual(int(layout[1:])*group["workers"], 16)
            self.assertEqual(order(layout, 0), order(layout, 1)[::-1])
            self.assertLess(group["busiest"], 16*3*16**3)
            for pair in group["pairs"]:
                self.assertEqual(pair["incident"]["mixed_ticks"], 12)
                self.assertEqual(pair["incident"]["received_bytes"], pair["shared"]["received_bytes"])

    def test_allocation_overlap_and_missing_census(self):
        part = self.runs["r4-0"]["runs"]["shared"]
        sample = part["allocation"][0]
        sample[0] = sample[1]+1
        with self.assertRaisesRegex(ValueError, "CPU census"):
            self.review()
        part["allocation"] = []
        with self.assertRaisesRegex(ValueError, "CPU census"):
            self.review()

    def test_different_parent(self):
        self.runs["r4-0"]["serial"] += 1
        with self.assertRaisesRegex(ValueError, "wrong parent"):
            self.review()

    def test_repeated_job_and_wrong_order(self):
        entry = self.runs["r4-0"]
        saved = entry["job"]
        entry["job"] = self.runs["r8-1"]["job"]
        with self.assertRaisesRegex(ValueError, "job coverage"):
            self.review()
        entry["job"] = saved
        entry["runs"] = dict(reversed(list(entry["runs"].items())))
        with self.assertRaisesRegex(ValueError, "launch order"):
            self.review()

    def test_identical_corrupt_ranks(self):
        for report in self.runs["r4-0"]["runs"]["shared"]["reports"]:
            words = report["trace"][0].split()
            words[14] = "0.91"
            report["trace"][0] = " ".join(words)
        with self.assertRaisesRegex(ValueError, "different serial trace"):
            self.review()

    def test_missing_support_derivative(self):
        report = self.runs["r4-0"]["runs"]["incident"]["reports"][0]
        lines = report["diagnostics"]
        pos = next(i for i, line in enumerate(lines) if line.startswith("SUPPORTS 0 1 "))
        words = lines[pos].split()
        words[7] = "0"
        lines[pos] = " ".join(words)
        with self.assertRaisesRegex(ValueError, "support coverage"):
            self.review()

    def test_invalid_thread_budget(self):
        self.runs["r4-0"]["runs"]["shared"]["threads"] += 1
        with self.assertRaisesRegex(ValueError, "rank setup"):
            self.review()


if __name__ == "__main__":
    unittest.main()
