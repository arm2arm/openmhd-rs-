import math
import struct
import unittest

from map_q import measure


class Maps(unittest.TestCase):
    def test_cells(self):
        r = measure(struct.pack("<4f", 0.5, 1.5, 1, 12), 2)
        self.assertAlmostEqual(r["column"], 1)
        self.assertAlmostEqual(r["pressure"], 6.5)
        self.assertAlmostEqual(r["q"], 1.5*math.sqrt(10/3)/(0.2*math.pi))

    def test_truncated(self):
        with self.assertRaises(ValueError):
            measure(bytes(15), 2)

    def test_invalid(self):
        for v in (0, -1, math.nan, math.inf):
            with self.assertRaises(ValueError):
                measure(struct.pack("<4f", 1, 1, 1, v), 2)


if __name__ == "__main__":
    unittest.main()
