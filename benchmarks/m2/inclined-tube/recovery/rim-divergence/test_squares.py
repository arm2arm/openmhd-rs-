import math
import unittest

from squares import BANDS, compare, mask


class Accounting(unittest.TestCase):
    def test_signed(self):
        # The rim adds 5, the rest removes 3. Use a common denominator of 4.
        bins = dict(zip(BANDS, [[0], [1], [2], [3]]))
        a, b = [2., 0., -2., 0.5], [1., 0., 3., 0.5]
        rms = tuple(math.sqrt(sum(x*x for x in c)/4) for c in (a, b))
        report = compare(a, b, {"fixed": bins}, rms)
        split = report["partitions"]["fixed"]
        self.assertEqual(report["mean_square_change"], .5)
        self.assertEqual(split["regions"]["rim"]["share"], 2.5)
        self.assertEqual(split["regions"]["rim"]["cross"], -5.)
        self.assertEqual(split["remainder"], -.75)
        self.assertEqual(split["larger"], "rim")
        stable = compare(a, a, {"fixed": bins}, [rms[0]]*2)
        self.assertIsNone(stable["partitions"]["fixed"]["regions"]["rim"]["share"])
        with self.assertRaises(ValueError):
            compare(a, b, {"bad": dict(bins, rim=[1])}, rms)

    def test_membership(self):
        for n in (16, 32):
            for tick in (11, 12, 13):
                ids = mask(n, tick)
                self.assertEqual(sum(map(len, ids.values())), 2*n**3)
                self.assertTrue(all(ids.values()))
        with self.assertRaises(ValueError):
            mask(16, 14)
