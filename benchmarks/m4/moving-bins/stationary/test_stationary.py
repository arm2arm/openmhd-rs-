"""Regression checks on the archived timing experiment, never live CI timings."""
import unittest
from pathlib import Path
from statistics import median

import instrument
import summary


class StationaryTiming(unittest.TestCase):
    def setUp(self):
        self.data = summary.read_archive()

    def test_build_pair(self):
        before, after = self.data["builds"]
        self.assertEqual(before["revision"], "21351b815ee48be34ebe832fe1a7eb8f5095e152")
        self.assertEqual(after["revision"], "fa6fc9188f1fa65fc4c5bd5683a40e6bc23f945e")
        self.assertEqual(before["patch_sha256"], after["patch_sha256"])
        for build in before, after:
            self.assertEqual(build["instrumented_sha256"], instrument.EXPECTED)
        self.assertNotEqual(before["binary_sha256"], after["binary_sha256"])

    def test_six_orders_and_published_values(self):
        runs = summary.summarize(self.data)
        self.assertEqual(len(runs), 6)
        self.assertIn("\n".join(summary.table(runs)),
                      Path(__file__).with_name("README.md").read_text())
        for tag, seconds, rows in [("A", 230.98, 2097152), ("B", 18.78, 0)]:
            times = [r[tag]["geometry_ns"] / 1e9 for r in runs.values()]
            self.assertAlmostEqual(median(times), seconds, places=2)
            for r in runs.values():
                self.assertEqual(r[tag]["quadratic_fits"], rows)
                self.assertEqual(r[tag]["linear_fits"], rows)

    def test_incomplete_or_duplicate_allocation(self):
        orders = self.data["orders"]
        orders["ABC"]["job"] = orders["CBA"]["job"]
        with self.assertRaisesRegex(ValueError, "duplicate job"):
            summary.summarize(self.data)
        del orders["ABC"]
        with self.assertRaisesRegex(ValueError, "missing execution order"):
            summary.summarize(self.data)

    def test_wrong_clock_trace_or_missing_tick(self):
        samples = self.data["orders"]["BAC"]["samples"]
        samples["B"]["trace_sha256"] = summary.EQUAL
        with self.assertRaisesRegex(ValueError, "trace changed"):
            summary.summarize(self.data)
        samples["B"]["trace_sha256"] = summary.MIXED
        samples["C"]["ticks"].pop()
        with self.assertRaisesRegex(ValueError, "tick count"):
            summary.summarize(self.data)

    def test_overlap_or_invalid_fit_count(self):
        samples = self.data["orders"]["CAB"]["samples"]
        samples["A"]["from_ns"] = samples["C"]["to_ns"] - 1
        with self.assertRaisesRegex(ValueError, "overlapping"):
            summary.summarize(self.data)
        samples["A"]["from_ns"] += 1
        samples["B"]["ticks"][0][-4] = 1
        with self.assertRaisesRegex(ValueError, "fit count"):
            summary.summarize(self.data)


if __name__ == "__main__":
    unittest.main()
