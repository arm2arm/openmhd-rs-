"""Independently replay support allocation against the validated clock and sweep route."""
import gzip
import json
from pathlib import Path
import unittest

from dyadic import SUPPORT_SOURCE, sha, summarize

HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_incident_supports").resolve() / SUPPORT_SOURCE[:10]
RUNNER = "3ce92a41c86a7ba5325fda41bcbca04f31fe8859167e05cdc95c2d6ecd5c6d4f"


class IncidentSupport(unittest.TestCase):
    def setUp(self):
        raw = DATA/"runs.json.gz"
        self.assertEqual(sha(raw), "2286060cf979aa3fde7668e2ba77211a0197dca38b8efce2fe704ed63803458e")
        self.jobs = json.loads(gzip.decompress(raw.read_bytes()))

    def review(self):
        return summarize(self.jobs, RUNNER, SUPPORT_SOURCE)

    def test_histories_and_coverage(self):
        result = self.review()
        expected = DATA/"summary.json"
        self.assertEqual(sha(expected), "68260056502a548d313ecb5250120277d93e1517d64f138480e527eed78a2b10")
        self.assertEqual(result, json.loads(expected.read_bytes()))
        self.assertEqual({j["job"] for j in self.jobs.values()}, {4522, 4523, 4524, 4525, 4526, 4527})
        for case, total in (("irregular", 537), ("small", 1536)):
            full = result[case]["shared"]
            local = result[case]["incident"]
            self.assertEqual(full["swept"], 16*total)
            self.assertEqual(local["mixed_ticks"], 12)
            self.assertEqual(local["polygon_rates"], local["support_faces"])
            self.assertEqual(local["retained"], full["retained"])
            self.assertLess(max(local["polygon_rates"]), full["swept"])
        restart = result["restart"]["restart"]
        self.assertEqual(restart["pending"], 32)
        self.assertEqual(restart["mixed_ticks"] + result["prefix"]["prefix"]["mixed_ticks"], 12)

    def diagnostics(self, case="irregular", tag="incident"):
        return self.jobs[case]["runs"][tag]["reports"][0]["diagnostics"]

    def change(self, index, value, message, case="irregular", step=1):
        lines = self.diagnostics(case)
        pos = next(i for i, line in enumerate(lines) if line.startswith(f"SUPPORTS 0 {step} "))
        original = lines[pos]
        row = original.split()
        row[index] = str(value)
        lines[pos] = " ".join(row)
        with self.assertRaisesRegex(ValueError, message):
            self.review()
        lines[pos] = original

    def test_synced_and_mixed_cannot_change_places(self):
        self.change(3, 0, "support close")
        self.change(3, 1, "support close", step=4)

    def test_missing_and_stale(self):
        self.change(2, 2, "support step")
        lines = self.diagnostics("restart", "restart")
        lines.pop(next(i for i, line in enumerate(lines) if line.startswith("SUPPORTS ")))
        with self.assertRaisesRegex(ValueError, "support clock"):
            self.review()

    def test_face_rate_and_route_must_match(self):
        self.change(4, 0, "support coverage")
        self.change(7, 0, "support coverage")
        self.change(8, 0, "support routing")
        self.change(9, 0, "support routing")
        self.change(5, 0, "support inventory")
        self.change(6, 0, "support inventory")
        self.change(6, 1000000, "product vertex contacts", case="small")

    def test_control_must_retain_dense_support(self):
        lines = self.diagnostics("small", "shared")
        lines.append("SUPPORTS 0 1 1 10 40 280 10 10 1536")
        with self.assertRaisesRegex(ValueError, "support clock"):
            self.review()

    def test_equal_but_incorrect_rank_histories(self):
        for report in self.jobs["irregular"]["runs"]["incident"]["reports"]:
            words = report["trace"][0].split()
            words[14] = "0.91"
            report["trace"][0] = " ".join(words)
        with self.assertRaisesRegex(ValueError, "different serial trace"):
            self.review()


if __name__ == "__main__":
    unittest.main()
