"""Corrupt the extension after decompression to check its scientific constraints."""
from copy import deepcopy
import unittest

from check_b01_extension import DEFAULT, THROUGH, checked, comparison, packets, prefix, verify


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
