"""Small exact controls for the archived phase comparison."""
import struct
import unittest

from extract import binary, projection, series, stage
from phase import chord, difference, reading


class Phase(unittest.TestCase):
    def test_alignment(self):
        a = list(range(65))
        b = list(range(129))
        b[32] += 3
        b[96] -= 2
        rows, summary = difference(a, b, range(1, 65))
        self.assertEqual(rows[32], [32, 32, 0, 30, 35])
        self.assertEqual(rows[16][2], 3)
        self.assertEqual(rows[48][2], -2)
        self.assertEqual(summary["same_phase"][0]["positive"], 1)
        self.assertEqual(summary["same_phase"][1]["positive"], 64)
        with self.assertRaisesRegex(ValueError, "traversal"):
            chord(b[:-1])

    def test_clipping(self):
        curve = [(.25, 1.), (.5, 4.), (1., 1.)]
        self.assertIsNone(reading(curve, .125, .25, 0., True))
        self.assertEqual(reading(curve, .375, 0., 0., True), [2., 2., 2.])
        self.assertEqual(reading(curve, .5, .25, .5, False), [4., .5, 4.5])

    def test_ledger(self):
        rows = series([(3., 1., 2.), (2., 5., 4.)], 4., 1.)
        self.assertEqual(rows[1], [.25, -.25, -.5, -.25, -.25])
        self.assertEqual(rows[-1], [1.25, 0., .25, .25, 0.])
        with self.assertRaisesRegex(ValueError, "mixed"):
            series([(1., 1., 1.), (2., 2., None)], 1., 1.)

    def test_damage(self):
        tokens = [1., 0., 0.]*7 + [0.]*6
        line = "1 " + ("f"*64+" ")*3 + " ".join(map(str, tokens))
        row = [1., 0., 0.]*3
        self.assertEqual(projection(line, 1, row, row)[0], [1., 0.])
        with self.assertRaisesRegex(ValueError, "different frozen"):
            projection(line, 1, row, row[:6]+[0., 0., 0.])
        with self.assertRaisesRegex(ValueError, "stage order"):
            stage("1 0 "+"d"*64+" 0"*17, 1, 20)
        with self.assertRaisesRegex(ValueError, "short frame"):
            binary(b"PAIRED_TUBE_1 16\n"+struct.pack("<Q", 0), 16, "local", {}, [])
