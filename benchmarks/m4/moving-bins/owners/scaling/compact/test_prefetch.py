"""Replay rank-local scheduling with the prior geometry comparison as a control."""
import json
from pathlib import Path
import unittest

from prefetch import REFERENCE, SOURCE, sha, summarize, verify

HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference").resolve()


class Prefetch(unittest.TestCase):
    def setUp(self):
        before = DATA / "m3_lloyd_scaling/0f11c9bae6/matrix.json"
        current = DATA / "m3_lloyd_prefetch" / SOURCE[:10] / "matrix.json"
        self.assertEqual(sha(before), REFERENCE)
        self.assertEqual(sha(current), "4ecfe0844dceff39d17b96867e7f08643871ccad13b21f13f6d496d2d837da91")
        self.previous = json.loads(before.read_bytes())
        self.raw = json.loads(current.read_bytes())
        self.rows = self.raw["records"]
        self.row = next(r for r in self.rows if r["side"] == 16 and r["ranks"] == 8)

    def test_paired_results(self):
        self.assertEqual(self.raw["reference"], REFERENCE)
        self.assertEqual(self.raw["build"], 4281)
        self.assertEqual(self.raw["features"], ["large-geometry-budget"])
        self.assertEqual(self.raw["runner"], "2d12b5843368f156dcb3c670fac2b3d33e13552a")
        self.assertEqual(self.raw["launch"], sha(HERE/"prefetch.sh"))
        self.assertEqual(self.row["verifier"], sha(HERE/"prefetch.py"))
        self.assertEqual(self.raw["affinity"], self.previous["affinity"])
        self.assertEqual(self.raw["toolchain"], self.previous["toolchain"])
        self.assertEqual({r["job"] for r in self.rows}, set(range(4282, 4290)))
        results = summarize(self.rows, self.previous)
        self.assertEqual(self.raw["summary"], results)
        self.assertEqual(results["16-8"]["active"], [4]*8)
        self.assertEqual(results["16-8"]["max_work"], 1024)
        self.assertEqual(results["8-8"]["active"], [8])

    def test_wrong_tile_in_all_pairs(self):
        # Even if the producer always clips its exact share, one tile is short.
        for pair in self.row["pairs"]:
            for rows in pair.values():
                counts = rows[0]["tiles"]
                counts[0] -= 1
                counts[4] += 1
        with self.assertRaisesRegex(ValueError, "incomplete tile"):
            verify(self.row, self.previous)

    def test_a_missing_clip_or_change_in_timing_order(self):
        pair = self.row["pairs"][1]
        pair["prefetch"][0]["work"] -= 1
        with self.assertRaisesRegex(ValueError, "changed placement, work or cut"):
            verify(self.row, self.previous)
        pair["prefetch"][0]["work"] += 1
        self.row["pairs"][1] = dict(reversed(list(pair.items())))
        with self.assertRaisesRegex(ValueError, "launch order"):
            verify(self.row, self.previous)

    def test_geometry_changed_in_both_schedules(self):
        for pair in self.row["pairs"]:
            for rows in pair.values():
                for rank in rows:
                    rank["digest"] = "0"*64
        with self.assertRaisesRegex(ValueError, "changed geometry or traffic"):
            verify(self.row, self.previous)

    def test_incomplete_measurement(self):
        with self.assertRaisesRegex(ValueError, "incomplete matrix"):
            summarize(self.rows[:-1], self.previous)


if __name__ == "__main__":
    unittest.main()
