"""Lightweight regressions, runnable on the serial CI host with the standard library."""
import gzip
import json
import unittest

from archive import DEFAULT, check, check_ordered, verify_run


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.case = json.loads((DEFAULT / "cases.json").read_bytes())["standing-0"]
        self.packet = json.loads(gzip.decompress(
            (DEFAULT / "current/standing-0.json.gz").read_bytes()))

    def verify(self):
        return verify_run(self.packet, self.case, "standing-0", 0, "current")

    def test_six_frames_and_per_build_counts(self):
        result = check(DEFAULT)
        self.assertEqual(result["intervals_per_build"], 1540)
        self.assertEqual(result["cell_stage_checks_per_build"], 1576960)
        self.assertFalse(result["full_period"])
        self.assertFalse(result["identical_fitted_residuals"])
        self.assertEqual(result["changed_values"], 7)
        self.assertEqual(check_ordered(DEFAULT, result), 2**-72)
        result["frames"]["standing-0"]["runs"]["current"]["job"] = "2458"
        with self.assertRaises(ValueError):
            check_ordered(DEFAULT, result)
        self.assertEqual(result["peak_difference"], 2**-74)
        for frame in result["frames"].values():
            self.assertGreater(frame["changed_intervals"], 0)
            self.assertEqual(frame["distinguishes"], dict(
                omit_divergence=True, omit_damping=True, freeze_source=False, freeze_radius=False))

    def test_reject_bad_intervals(self):
        row = self.packet["intervals"][15]
        for key, bad in (("first", 0), ("last", 0), ("phi_span", 0.0),
                         ("predictor", 2.1e-13), ("corrector", 2.1e-13),
                         ("volume_change", float("nan")), ("lost", -1)):
            with self.subTest(key=key):
                good, row[key] = row[key], bad
                with self.assertRaises(ValueError):
                    self.verify()
                row[key] = good
        self.packet["intervals"].pop()
        with self.assertRaises(ValueError):
            self.verify()

    def test_reject_wrong_build_trace_or_checkpoint(self):
        hashes = self.packet["record"]["hashes"]
        for key in ("binary", "comparison_native", "comparison_checkpoint"):
            with self.subTest(key=key):
                good, hashes[key] = hashes[key], "1" * 64
                with self.assertRaises(ValueError):
                    self.verify()
                hashes[key] = good
        self.packet["record"]["job"] = "2458"
        with self.assertRaises(ValueError):
            self.verify()


if __name__ == "__main__":
    unittest.main()
