"""Manufactured controls. Each method runs in its own REANA workflow."""

import math
import unittest

from sampling import cuts, density_factor, probe, select, tilings


class Sampling(unittest.TestCase):
    def test_exact_ratio(self):
        pair = cuts(dict(side=32, dm=8.), dict(side=64, dm=1.), 100)
        self.assertEqual(pair["nominal"], [100, 800])
        self.assertEqual(pair["strict"], pair["nominal"])
        self.assertEqual(pair["relative_offset"], 0.)

    def test_rounded_edge(self):
        low = dict(side=32, dm=8.)
        for offset, expected in ((0., [64, 513]), (2., [65, 512])):
            fine = dict(side=64, dm=math.nextafter(1., offset))
            pair = cuts(low, fine, 64)
            self.assertEqual(pair["nominal"], [64, 512])
            self.assertEqual(pair["strict"], expected)

    def test_mismatch(self):
        for fine in (dict(side=96, dm=1/27), dict(side=64, dm=.12),
                     dict(side=64, dm=math.nan), dict(side=16, dm=8.)):
            with self.assertRaises(ValueError):
                cuts(dict(side=32, dm=1.), fine, 64)

    def test_half_open(self):
        snap = dict(retained_from=64, hosts=[dict(row=i, n=n)
                    for i, n in enumerate((64, 99, 100, 101, 511, 512, 800))])
        self.assertEqual([r["n"] for r in select(snap, 100, 512)], [100, 101, 511])
        self.assertEqual([r["n"] for r in select(snap, 800)], [800])
        self.assertEqual(select(snap, 801), [])

    def test_incomplete(self):
        for floor, cut in ((64, 63), (100, 64)):
            with self.assertRaises(ValueError):
                select(dict(retained_from=floor, hosts=[]), cut)
        with self.assertRaises(ValueError):
            select(dict(retained_from=64, hosts=[dict(row=1, n=64)]*2), 64)

    def test_occupancy(self):
        q = probe([1., 3.], [1., 8.], 3., 1., 1.)
        self.assertEqual(q["cells"], 2)
        self.assertEqual(q["effective"], 1.6)
        self.assertEqual(q["across"], 2.)
        self.assertEqual(probe([3.]*4, [1.]*4, 1., 1., 1.)["effective"], 4.)

    def test_absence(self):
        q = probe([], [], 3., 1., 1.)
        self.assertEqual(q["cells"], 0)
        self.assertIsNone(q["across"])
        self.assertIsNone(q["max_density"])
        with self.assertRaises(ValueError):
            probe([1.], [0.], 1., 1., 1.)

    def test_units(self):
        expected = (1.3271244e30/6.67430e-11/.678)/(3.085677581491367e22/.678)**3
        self.assertTrue(math.isclose(density_factor(.5), 8*expected, rel_tol=1e-14))
        threshold = density_factor(1.)
        self.assertEqual(probe([1.], [1.], 1., 1., threshold)["above"], 0)
        self.assertEqual(probe([1.], [1.], 1., .5, threshold)["above"], 1)

    def test_tiles(self):
        rows = tilings([[x, 0., 0.] for x in [0., 25., 49., 50., 75., 99.]])
        self.assertEqual(rows["tiles"][0], [3, 3, 0, 0, 0, 0, 0, 0])
        self.assertEqual(rows["tiles"][4], [3, 3, 0, 0, 0, 0, 0, 0])
        self.assertEqual(tilings([[75., 25., 25.]])["tiles"][-1][1], 1)
        self.assertEqual(tilings([[25., 25., 25.]])["tiles"][-1][0], 1)
        self.assertEqual(tilings([[0., 0., 0.]]*20)["at_least_20"], 8)
        with self.assertRaises(ValueError):
            tilings([[100., 0., 0.]])


if __name__ == "__main__":
    unittest.main()
