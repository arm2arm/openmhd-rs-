"""Check the decomposition and the raw binary layout independently."""
import math
import struct
import unittest

from interaction import read_pair, split


class Reader(unittest.TestCase):
    def test_interaction(self):
        def field(x):
            return [(x, 0., 0.)]
        states = dict(drift=field(1), mean=field(2), jump=field(-1), both=field(.5))
        result = split(field(1), states)
        self.assertEqual(result["energy"]["measurement"], -4.)
        self.assertEqual(result["energy"]["evolution"], .25)
        self.assertAlmostEqual(result["axial"]["measurement"], -2/math.sqrt(5))
        self.assertAlmostEqual(result["axial"]["evolution"], .5/math.sqrt(5))
        self.assertEqual(result["rms"], dict(mean_minus_drift=1., jump_minus_drift=2.,
                                             both_minus_additive=.5))
        states["both"] = []
        with self.assertRaisesRegex(ValueError, "sizes"):
            split(field(1), states)

    def test_layout(self):
        def frame(step, drift, replay):
            row = [9.]*26
            row[10:13] = [drift, 2., 3.]
            row[20:23] = [replay, 2., 3.]
            return struct.pack("<Q", step) + 2*struct.pack("<26d", *row)
        header = b"PAIRED_TUBE_1 1\n"
        initial, end = frame(0, 1, 1), frame(4, 4, 5)
        good = header+initial+end
        self.assertEqual(read_pair(good, 1), tuple([(x, 2., 3.)]*2 for x in (1, 4, 5)))
        for bad in (header+frame(0, 1, 2)+end, header+end+initial, good[:-8], good+b"x"):
            with self.assertRaises(ValueError):
                read_pair(bad, 1)
