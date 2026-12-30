"""Regression checks for the two-index volume output."""
import lzma
from pathlib import Path
import unittest

from slices import read_slice


class Slices(unittest.TestCase):
    def test_native_records(self):
        path = Path("planes-volume-zero.xz")
        if not path.is_file():
            path = Path(__file__).parent/"rows"/path
        lines = (line for line in lzma.open(path, "rt") if line.startswith("SLICE "))
        for step in range(33):
            rows = [read_slice(lines, step, i) for i in range(8)]
            self.assertTrue(all(row[0] > 0 and 0 <= row[1] < 1 for row in rows))
        self.assertIsNone(next(lines, None))

    def test_wrong_indices_and_width(self):
        correct = "SLICE 32 5 " + "1 "*10
        self.assertEqual(read_slice(iter([correct]), 32, 5), [1.]*10)
        for bad in (correct[6:], correct.replace("32 5", "5 32"), correct.replace("5 ", ""),
                    correct+"0", correct[:-2], correct[:-2]+"NaN"):
            with self.assertRaises(ValueError):
                read_slice(iter([bad]), 32, 5)


if __name__ == "__main__":
    unittest.main()
