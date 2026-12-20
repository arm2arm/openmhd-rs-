"""Preserve clock rejections and the measured failures under gas refinement."""
import csv
from hashlib import sha256
import io
import math
from pathlib import Path
import unittest

import resolution

ARCHIVE = Path(__file__).resolve().parents[11] / "tests/reference/m4_adaptation/c1011b8455"


class Resolution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        report = ARCHIVE / "measurements.json.gz"
        cls.data = resolution.read_report(report)
        encoded = resolution.encode(cls.data)
        if sha256(encoded).hexdigest() != "d111b090c9ca2e106cb81ba19655be939e2f02f1b8916d53f5a1080381faa9b6":
            raise ValueError("unexpected nnewl2 measurements")
        text = io.StringIO()
        resolution.write_csv(cls.data, text)
        cls.rows = list(csv.reader(text.getvalue().splitlines()))

    def test_orders_replay(self):
        with (ARCHIVE / "norms.csv").open(newline="") as stream:
            expected = list(csv.reader(stream))
        self.assertEqual(len(expected), 625)
        self.assertEqual(len(self.rows), len(expected))
        self.assertEqual(self.rows[0], expected[0])
        for a, b in zip(self.rows[1:], expected[1:]):
            self.assertEqual(a[:8], b[:8])
            self.assertEqual(len(a), len(b))
            for x, y in zip(a[8:], b[8:]):
                if x and y:
                    self.assertTrue(math.isclose(float(x), float(y), rel_tol=1e-13, abs_tol=1e-15))
                else:
                    self.assertEqual(x, y)

    def test_original_clocks_and_repeats(self):
        jobs = []
        for sub, series in self.data.items():
            for case, arm in series.items():
                fast_motion = "-fast-" in case and not case.startswith("fixed-")
                stop = "32" if fast_motion else "16"
                self.assertEqual(set(arm), {"8", "16", "32"} if sub == "4" or fast_motion else {"8", "16"})
                for side, record in arm.items():
                    self.assertEqual(len(record["jobs"]), 2)
                    jobs.extend(record["jobs"])
                    self.assertEqual("failure" in record, sub == "1" and side == stop)
        self.assertEqual(len(jobs), 128)
        self.assertEqual(len(set(jobs)), len(jobs))

    def test_magnetic_limits_and_rates(self):
        hits = 0
        for row in self.rows[1:]:
            if row[0] != "4":
                continue
            hits += 1
            self.assertEqual(row[7], "False")
            self.assertGreater(float(row[8]), 1e-10)
            if row[4] == "32":
                self.assertLess(float(row[9]), 0)
                self.assertLess(float(row[13]), 0)
            if row[4] == "16" and row[6] == "face_limited":
                self.assertGreater(float(row[9]), 0)
        self.assertEqual(hits, 432)


if __name__ == "__main__":
    unittest.main()
