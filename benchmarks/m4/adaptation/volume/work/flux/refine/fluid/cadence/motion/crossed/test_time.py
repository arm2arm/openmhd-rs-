"""Keep the original magnetic failure visible under finer gas clocks."""
from copy import deepcopy
import csv
import io
import unittest

import check_time


class TimeStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.original = check_time.load()
        cls.rows = check_time.reduce_all(cls.data, cls.original)

    def test_comparisons_and_clock_refinement(self):
        buffer = io.StringIO()
        check_time.write_csv(self.rows, buffer)
        header, *rows = list(csv.reader(buffer.getvalue().splitlines()))
        self.assertEqual(len(rows), 24)
        for row in rows:
            self.assertEqual(len(row), len(header))
            values = dict(zip(header, row))
            self.assertTrue(2.0 < float(values["order"]) < 2.01)
            self.assertLess(float(values["rms_difference_cell_ls"]),
                            .00131*float(values["rms_linear"]))

    def test_all_evolved_frames_fail(self):
        frames = [f for record in self.data for r in record["series"].values()
                  for f in r["frames"][1:]]
        self.assertEqual(len(frames), 72)
        for frame in frames:
            self.assertFalse(frame["passes"])
            self.assertGreater(min(frame["div"]), 1.e-10)

    def test_final_short_waves(self):
        for clock in ("fast", "mixed"):
            middle, fine = [r["series"]["16"]["frames"][-1]["symbol"] for r in self.data
                            if r["side"] >= 16 and r["clock"] == clock]
            self.assertLess(fine["low"], middle["low"])
            self.assertGreater(fine["rms"], middle["rms"])
            for sample in (middle, fine):
                self.assertGreater((sample["short"]/sample["rms"])**2, .74)

    def test_changed_original_is_rejected(self):
        records = deepcopy(self.data)
        records[0]["series"]["4"]["trace"] = "0"*64
        with self.assertRaisesRegex(ValueError, "original trajectory"):
            check_time.reduce_all(records, self.original)

    def test_corrupted_spectrum_is_rejected(self):
        records = deepcopy(self.data)
        records[1]["series"]["8"]["frames"][2]["symbol"]["shells"][1] = 1.
        with self.assertRaisesRegex(ValueError, "Parseval"):
            check_time.reduce_all(records, self.original)

    def test_duplicate_run_is_rejected(self):
        records = deepcopy(self.data)
        records[1]["series"]["16"]["jobs"][0] = records[0]["series"]["8"]["jobs"][0]
        with self.assertRaisesRegex(ValueError, "unique jobs"):
            check_time.reduce_all(records, self.original)


if __name__ == "__main__":
    unittest.main()
