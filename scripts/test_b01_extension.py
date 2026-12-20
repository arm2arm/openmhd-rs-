"""Corrupt the extension after decompression to check its scientific constraints."""
from copy import deepcopy
import unittest

from check_b01_extension import (DEFAULT, SERIES, THROUGH, checked, comparison, packets,
                                 prefix, verified_prefix, verified_prefixes, verify)


class ExtensionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.earlier, cls.record = prefix.load()
        cls.frames, cls.receipts, cls.pins = packets(DEFAULT, THROUGH)
        # Each read-only regression uses its own fully checked endpoint.
        # Corruption tests below still exercise independent inputs.
        cls.archives = {end: (frames, record)
                        for end, frames, record in verified_prefixes(max(SERIES))}

    def test_prefix_order_and_bounds(self):
        self.assertEqual(list(self.archives), sorted(SERIES))
        for end in (None, float(THROUGH), THROUGH - 1, max(SERIES) + 1):
            with self.subTest(end=end), self.assertRaises(ValueError):
                verified_prefix(end)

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
        histories, record = self.archives[40]
        self.assertEqual(record["after"], THROUGH)
        self.assertEqual(len(record["files"]), 14)
        jobs = {row["job"] for frame in histories.values() for row in frame["windows"]}
        self.assertEqual(len(jobs), 6 * 40)
        for label, frame in histories.items():
            stages = 2*sum(w["accepted_steps"] for w in frame["windows"])
            self.assertEqual(record["frames"][label]["stages"], stages)
            self.assertEqual(frame["windows"][-1]["window"], 40)

    def test_through_44(self):
        frames, record = self.archives[44]
        self.assertEqual(record["after"], 40)
        self.assertFalse(record["full_period"])
        self.assertEqual(sum(r["stages"] for r in record["frames"].values()), 135752)
        self.assertEqual(sum(r["added_stages"] for r in record["frames"].values()), 12324)
        self.assertEqual(len({r["job"] for f in frames.values() for r in f["windows"]}), 264)
        self.assertLessEqual(record["maximum_new_L1"], 1e-8)

    def check_increment(self, end, stages, added):
        frames, record = self.archives[end]
        self.assertEqual(record["after"], end-4)
        self.assertFalse(record["full_period"])
        self.assertEqual(len({r["job"] for f in frames.values() for r in f["windows"]}), 6*end)
        for frame in frames.values():
            self.assertEqual(frame["windows"][-1]["window"], end)
            self.assertEqual(len(frame["windows"]), end)
        for wave in ("standing", "travelling"):
            group = [r for k, r in record["frames"].items() if k.startswith(wave+"-")]
            self.assertEqual(len(group), 3)
            self.assertEqual(sum(r["stages"] for r in group), stages)
            self.assertEqual(sum(r["added_stages"] for r in group), added)
            self.assertLessEqual(max(r["max_new_drift"] for r in group), 1e-9)
        self.assertLessEqual(record["maximum_new_L1"], 1e-8)

    def test_through_48(self):
        self.check_increment(48, 74040, 6164)

    def test_through_52(self):
        self.check_increment(52, 80210, 6170)

    def test_through_56(self):
        self.check_increment(56, 86374, 6164)

    def test_through_60(self):
        self.check_increment(60, 92538, 6164)

    def test_through_64(self):
        self.check_increment(64, 98702, 6164)

    def test_through_68(self):
        self.check_increment(68, 104862, 6160)

    def test_through_72(self):
        self.check_increment(72, 111022, 6160)

    def test_through_76(self):
        self.check_increment(76, 117186, 6164)

    def test_through_80(self):
        self.check_increment(80, 123348, 6162)

    def test_through_84(self):
        self.check_increment(84, 129512, 6164)

    def test_through_88(self):
        self.check_increment(88, 135668, 6156)

    def test_through_92(self):
        self.check_increment(92, 141830, 6162)

    def test_through_96(self):
        self.check_increment(96, 147986, 6156)

    def test_through_100(self):
        self.check_increment(100, 154142, 6156)

    def test_through_104(self):
        self.check_increment(104, 160296, 6154)

    def test_through_108(self):
        self.check_increment(108, 166462, 6166)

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
