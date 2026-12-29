"""Analytic controls for fixed material trajectories."""
from collections import namedtuple
import math
import unittest

import source as s


class Affine(unittest.TestCase):
    def test_isentropic(self):
        for h in (1., 1.01, 2.):
            self.assertEqual(s.sources(.25, 1., h, .125), (0., 0.))

    def test_heat_ratio(self):
        for z in (.0001, .01, .5, 1., 3., 12.):
            old, exact = s.sources(.25, 2., 2.*math.exp(-z), .5)
            self.assertTrue(0 < old < exact)
            a = s.ALPHA
            self.assertAlmostEqual(old/exact, 2*a*math.tanh(z/2)/math.sinh(a*z), places=13)
        old, exact = s.sources(1., 1., math.exp(-.001), 1.)
        self.assertAlmostEqual((1-old/exact)*1e6, 17/108, places=6)

    def test_irregular_time_split(self):
        a, b = s.sources(.5, 1., .8125, .375)
        c, d = s.sources(.5, .8125, .5, .625)
        e, f = s.sources(.5, 1., .5, 1.)
        self.assertAlmostEqual(b+d, f, places=14)
        self.assertTrue(e < a+c < f)
        self.assertAlmostEqual(f, .25*(2**(2/3)-1), places=14)

    def test_spatial_split(self):
        for f in (.125, .25, .5, .9):
            m = (f, 1-f)
            widths = [(h*f, h*(1-f)) for h in (1., .875, .5)]
            row = s.four_way(m, widths, (.25, .75))
            self.assertAlmostEqual(row["children"]/row["merged"], f**3+(1-f)**3)
            self.assertAlmostEqual(row["merged"], row["merged_chord"])
            self.assertAlmostEqual(row["interaction"], 0.)

    def test_reversal(self):
        row = s.four_way((1., 1.), [(1., 1.), (.5, 1.5), (1., 1.)], (.5, .5))
        self.assertGreater(row["children"], 0.)
        self.assertEqual(row["merged"], 0.)
        self.assertEqual(row["chord"], 0.)
        self.assertEqual(row["merged_chord"], 0.)
        self.assertEqual(row["interaction"], row["children"])

    def test_thermal_replay(self):
        Gas = namedtuple("Gas", "m h entropy")
        a = Gas(1., 1., 2.)
        # r=4 for compression by a factor of eight.
        b = Gas(1., .125, 2.+(2/3)*.25*(8/5)*(14/9))
        shift, native, exact, error = s.corrected(a, b, 0., .875, 2.)
        self.assertLess(error, 1e-14)
        self.assertGreater(shift, 0)
        self.assertAlmostEqual(b.entropy+shift, 2.75)
        self.assertAlmostEqual(exact, .75)
        self.assertAlmostEqual(native, b.entropy-a.entropy)
        self.assertEqual(s.corrected(b, b._replace(h=1.), shift, .875, 2.)[0], shift)
        self.assertRaises(ValueError, s.corrected, a, b._replace(entropy=2.), 0., .875, 2.)
        self.assertRaises(ValueError, s.corrected, a, b._replace(m=2.), 0., .875, 2.)

    def test_signed_contrasts(self):
        table = dict(children=2., chord=3., merged=5., merged_chord=7., interaction=1.)
        recorded = {"128-768": 1.5, "128-384": 3.25, "64-384": 6.}
        exact = {"128-768": 2., "128-384": 3.5, "64-384": 6.75}
        out = s.accounting(recorded, exact, table)
        self.assertEqual(out["64-384"]["terms"],
                         dict(time=1., space=3., interaction=1., path=-.25, work=-.25))
        self.assertEqual(out["128-384"]["terms"],
                         dict(time=1., space=0., interaction=0., path=.5, work=.25))
        self.assertRaises(ValueError, s.accounting, recorded, exact, dict(table, interaction=0.))
        self.assertRaises(ValueError, s.accounting, recorded, exact, dict(table, children=2.1))

    def test_invalid_inputs(self):
        for x in (0., -1., math.inf, math.nan):
            for i in range(4):
                args = [1., 1., .5, .25]
                args[i] = x
                self.assertRaises(ValueError, s.sources, *args)
        self.assertRaises(ValueError, s.four_way, (1., 1.), [(1., 1.)]*2, (1., 1.))


if __name__ == "__main__":
    unittest.main()
