"""Corrupt the extension after decompression to check its scientific constraints."""
from copy import deepcopy
import unittest

from check_b01_extension import (DEFAULT, SERIES, THROUGH, checked, comparison, packets,
                                 prefix, verified_prefix, verify)


class ExtensionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.earlier, cls.record = prefix.load()
        cls.frames, cls.receipts, cls.pins = packets(DEFAULT, THROUGH)

    def test_from_zero_through_last_window(self):
        results = checked()
        self.assertEqual(len(results["frames"]), 6)
        self.assertEqual(len(results["files"]), 14)
        for label, frame in results["frames"].items():
            old = self.record["frames"][label]["metrics"]
            self.assertEqual(frame["stages"], old["stages"]+frame["added_stages"])
            self.assertGreaterEqual(frame["added_stages"], 4*256*2)
            self.assertLessEqual(frame["max_new_drift"], 1e-9)

    def test_joined_archive(self):
        histories, record = verified_prefix(40)
        self.assertEqual(record["after"], THROUGH)
        self.assertEqual(len(record["files"]), 14)
        jobs = {row["job"] for frame in histories.values() for row in frame["windows"]}
        self.assertEqual(len(jobs), 6 * 40)
        for label, frame in histories.items():
            stages = 2*sum(w["accepted_steps"] for w in frame["windows"])
            self.assertEqual(record["frames"][label]["stages"], stages)
            self.assertEqual(frame["windows"][-1]["window"], 40)

    def test_through_44(self):
        frames, record = verified_prefix(44)
        self.assertEqual(record["after"], 40)
        self.assertFalse(record["full_period"])
        self.assertEqual(sum(r["stages"] for r in record["frames"].values()), 135752)
        self.assertEqual(sum(r["added_stages"] for r in record["frames"].values()), 12324)
        self.assertEqual(len({r["job"] for f in frames.values() for r in f["windows"]}), 264)
        self.assertLessEqual(record["maximum_new_L1"], 1e-8)

    def test_through_48(self):
        frames, record = verified_prefix(48)
        self.assertEqual(record["after"], 44)
        self.assertFalse(record["full_period"])
        self.assertEqual(len({r["job"] for f in frames.values() for r in f["windows"]}), 288)
        for wave in ("standing", "travelling"):
            group = [r for k, r in record["frames"].items() if k.startswith(wave+"-")]
            self.assertEqual(len(group), 3)
            self.assertEqual(sum(r["stages"] for r in group), 74040)
            self.assertEqual(sum(r["added_stages"] for r in group), 6164)
            self.assertLessEqual(max(r["max_new_drift"] for r in group), 1e-9)
        self.assertLessEqual(record["maximum_new_L1"], 1e-8)

    def test_through_52(self):
        frames, record = verified_prefix(52)
        self.assertEqual(record["after"], 48)
        self.assertFalse(record["full_period"])
        self.assertEqual(len({r["job"] for f in frames.values() for r in f["windows"]}), 312)
        for wave in ("standing", "travelling"):
            group = [r for k, r in record["frames"].items() if k.startswith(wave+"-")]
            self.assertEqual(len(group), 3)
            self.assertEqual(sum(r["stages"] for r in group), 80210)
            self.assertEqual(sum(r["added_stages"] for r in group), 6170)
            self.assertLessEqual(max(r["max_new_drift"] for r in group), 1e-9)
        self.assertLessEqual(record["maximum_new_L1"], 1e-8)

    def test_through_56(self):
        frames, record = verified_prefix(56)
        self.assertEqual(record["after"], 52)
        self.assertFalse(record["full_period"])
        self.assertEqual(len({r["job"] for f in frames.values() for r in f["windows"]}), 336)
        for frame in frames.values():
            self.assertEqual(frame["windows"][-1]["window"], 56)
            self.assertEqual(len(frame["windows"]), 56)
        for wave in ("standing", "travelling"):
            group = [r for k, r in record["frames"].items() if k.startswith(wave+"-")]
            self.assertEqual(len(group), 3)
            self.assertEqual(sum(r["stages"] for r in group), 86374)
            self.assertEqual(sum(r["added_stages"] for r in group), 6164)
            self.assertLessEqual(max(r["max_new_drift"] for r in group), 1e-9)
        self.assertLessEqual(record["maximum_new_L1"], 1e-8)

    def test_through_60(self):
        frames, record = verified_prefix(60)
        self.assertEqual(record["after"], 56)
        self.assertFalse(record["full_period"])
        self.assertEqual(len({r["job"] for f in frames.values() for r in f["windows"]}), 360)
        for frame in frames.values():
            self.assertEqual(frame["windows"][-1]["window"], 60)
            self.assertEqual(len(frame["windows"]), 60)
        for wave in ("standing", "travelling"):
            group = [r for k, r in record["frames"].items() if k.startswith(wave+"-")]
            self.assertEqual(len(group), 3)
            self.assertEqual(sum(r["stages"] for r in group), 92538)
            self.assertEqual(sum(r["added_stages"] for r in group), 6164)
            self.assertLessEqual(max(r["max_new_drift"] for r in group), 1e-9)
        self.assertLessEqual(record["maximum_new_L1"], 1e-8)

    def test_reject_broken_join(self):
        earlier, record = verified_prefix(THROUGH)
        frames, checks, pins = packets(SERIES[40], 40, after=THROUGH)
        for fault in ("prefix", "duplicated_job", "checkpoint", "review", "missing_comparison"):
            with self.subTest(fault=fault):
                changed, evidence = dict(frames), dict(checks)
                label = "standing-0"
                data = changed[label] = deepcopy(frames[label])
                first = data["windows"][0]
                if fault == "prefix":
                    data["prefix"] = self.record["frames"][label]["packet"]
                elif fault == "duplicated_job":
                    first["job"] = earlier[label]["windows"][-1]["job"]
                elif fault == "missing_comparison":
                    evidence.pop(("standing", THROUGH+1))
                else:
                    first["parent_"+fault] = earlier[label]["windows"][-2][fault]["sha256"]
                with self.assertRaises(ValueError):
                    verify(earlier, record, changed, evidence, pins, 40, after=THROUGH)

    def test_parent_review_job_and_build(self):
        for fault in ("checkpoint", "review", "comparison", "duplicate", "solver", "period", "missing"):
            with self.subTest(fault=fault):
                frames = dict(self.frames)
                data = frames["standing-0"] = deepcopy(frames["standing-0"])
                first = data["windows"][0]
                if fault in ("checkpoint", "review"):
                    first["parent_"+fault] = "0"*64
                elif fault == "comparison":
                    first["comparison"] = data["windows"][1]["comparison"]
                elif fault == "duplicate":
                    first["job"] = self.earlier["standing-0"]["windows"][-1]["job"]
                elif fault == "solver":
                    data["solver"]["binary"] = "0"*64
                elif fault == "period":
                    data["full_period"] = True
                else:
                    data["windows"].pop()
                with self.assertRaises(ValueError):
                    verify(self.earlier, self.record, frames, self.receipts, self.pins, THROUGH)

    def test_clock_gauge_and_both_heun_means(self):
        for fault in ("tick", "enter", "offset", "predictor", "corrector"):
            with self.subTest(fault=fault):
                frames = dict(self.frames)
                data = frames["standing-0"] = deepcopy(frames["standing-0"])
                first = data["windows"][0]
                if fault == "tick":
                    first["intervals"][0][1] -= 1
                elif fault == "enter":
                    first["entering_offset"][1] = -0.
                elif fault == "offset":
                    first["accepted_offset"][0] += 1e-14
                else:
                    column = 2 if fault == "predictor" else 3
                    first["intervals"][0][column][2] += 1e-5
                with self.assertRaises(ValueError):
                    verify(self.earlier, self.record, frames, self.receipts, self.pins, THROUGH)

    def test_second_boost_and_physical_limits(self):
        rows = [self.frames[f"travelling-{i}"]["windows"][-1] for i in range(3)]
        solver = self.earlier["travelling-0"]["rounded_family"]
        for fault in ("missing", "parent", "native", "limits", "mean", "failed"):
            with self.subTest(fault=fault):
                receipt = deepcopy(self.receipts["travelling", THROUGH])
                pair = receipt["pairs"][1]
                if fault == "missing":
                    receipt["pairs"].pop()
                elif fault == "parent":
                    pair["parent_sha256"].reverse()
                elif fault == "native":
                    pair["raw_sha256"].reverse()
                elif fault == "limits":
                    pair["snapshots"][1]["maximum_normalized_L1"] = 1e-4
                elif fault == "mean":
                    pair["scaled_mean_difference"][0] = 2e-9
                else:
                    pair["passed"] = False
                with self.assertRaises(ValueError):
                    comparison("travelling", THROUGH, rows, receipt, solver)


if __name__ == "__main__":
    unittest.main()
