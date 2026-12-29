"""Small analytic and negative controls for the late-force reduction."""

import json
import math
import unittest

from check import (G, balance, compare, correction, enclosed, field, neighbours,
                   receipt, verdict)
from softening_case import BINARY, REVISION, SOURCE, arguments


POINTS = [(1, 2., (0.0625, 0., 0.)), (2, 3., (0.9375, 0., 0.)),
          (3, 1., (0.5, 0.5, 0.5))]


class Softening(unittest.TestCase):
    def test_spline_mass(self):
        for q, exact in [(0., 0.), (0.25, 263/1920), (0.5, 19/30),
                         (0.75, 1843/1920), (1., 1.), (3., 1.)]:
            self.assertAlmostEqual(enclosed(q), exact, delta=2e-15)
        for q in (-1., math.inf, math.nan):
            with self.assertRaises(ValueError):
                enclosed(q)

    def test_periodic_pair(self):
        pairs = list(neighbours(POINTS, 0.25, box=1.))
        self.assertEqual(pairs, [(1, 0, (-0.125, 0., 0.), 0.125)])
        count, change = correction(POINTS, pairs, 0.125 / 2.8, 0.25 / 2.8)
        self.assertEqual((count, set(change)), (1, {0, 1}))
        scale = G * (11 / 30) / 0.125**2
        for i, expected in enumerate((-3., 2.)):
            self.assertAlmostEqual(change[i][0] / scale, expected, delta=5e-14)
            self.assertEqual(change[i][1:], [0., 0.])
        self.assertLess(balance(POINTS, [change[0], change[1], (0., 0., 0.)]), 1e-14)
        # Exact support is excluded, even on a periodic seam.
        self.assertEqual(list(neighbours(POINTS, 0.125, box=1.)), [])
        with self.assertRaises(ValueError):
            list(neighbours(POINTS + [POINTS[0]], 0.25, box=1.))

    def test_inventory(self):
        header = b"id,mass,x,y,z,gx,gy,gz\n"
        rows = [b"1,2,0.0625,0,0,1,2,3\n", b"2,3,0.9375,0,0,1,2,3\n",
                b"3,1,0.5,0.5,0.5,1,2,3\n"]
        raw = header + b"".join(rows)
        self.assertEqual(field(raw, POINTS), [(1., 2., 3.)] * 3)
        for bad in (raw + rows[-1], header + b"".join(rows[:2]), header + b"".join(rows[::-1]),
                    raw.replace(b"1,2,0.", b"1,3,0."), raw.replace(b"0.0625", b"0.0626"),
                    raw.replace(b"1,2,3\n", b"1,2,nan\n")):
            with self.assertRaises(ValueError):
                field(bad, POINTS)

    def test_discrepancies(self):
        exact = {0: (3., 0., 0.), 1: (-2., 0., 0.)}
        large = [(0., 1., 0.)] * 3
        small = [(3., 1., 0.), (-2., 1., 0.), large[-1]]

        def checks():
            data = compare(POINTS, small, large, exact)
            return verdict(dict(net={"trial": 0.}, comparisons={"trial": dict(pairs=1, **data)}))

        self.assertTrue(all(checks().values()))
        small[2] = (1e-14, 1., 0.)
        self.assertFalse(checks()["trial_support"])
        small[0] = (-3., 1., 0.)
        self.assertFalse(checks()["trial_peak"])
        self.assertFalse(checks()["trial_rms"])

    def test_capture_identity(self):
        key = "eps010"
        record = dict(case=key, revision=REVISION, initial=SOURCE, binary=BINARY,
                      command=arguments(key), packet="a" * 64, raw="b" * 64)
        self.assertEqual(receipt(key, json.dumps(record)), record)
        for update in (dict(command=arguments("eps020")), dict(initial="0" * 64),
                       dict(binary="a" * 64), dict(revision="1" * 40), dict(raw="bad"),
                       dict(command=arguments(key)[:-1] + ["0.5"])):
            with self.assertRaises(ValueError):
                receipt(key, json.dumps({**record, **update}))


if __name__ == "__main__":
    unittest.main()
