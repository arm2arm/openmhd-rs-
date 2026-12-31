"""Small signed-rate and curl-range checks for the shared-state reader."""
import math
import unittest

from measure import native, rule, split


def sample():
    values = [1., .5, .3, .4, math.sqrt(.75), *([0.]*8), .5, .5, 0., 0., 0.]
    for energy in (1., .91, .75, .76):
        values.extend([energy, .1, 0., .3])
    return ["local", *(["a"*64]*5), *map(str, values)]


class Reader(unittest.TestCase):
    def test_rates(self):
        self.assertEqual(split(.5, .25, 1., .625, .125),
                         dict(face=-2., projection=6., screen=-3., net=1.))
        with self.assertRaisesRegex(ValueError, "clock"):
            split(.5, .25, 1., .625, 0.)

    def test_norm(self):
        prior = dict(energy=.5, axial=.1, translation=.3)
        values = sample()
        row = rule(values, prior, .5, 1.)
        self.assertEqual(row["norms"]["fraction"], .5)
        self.assertEqual(row["rates"]["energy"]["projection"], -.5)
        values[8] = ".2"
        with self.assertRaisesRegex(ValueError, "target norms"):
            rule(values, prior, .5, 1.)

    def test_power(self):
        values = sample()
        values[24] = ".99"
        with self.assertRaisesRegex(ValueError, "independent energy"):
            rule(values, {}, .5, 1.)

    def test_pressure(self):
        values = sample()
        values[17] = "1e-8"
        with self.assertRaisesRegex(ValueError, "stage checks"):
            rule(values, {}, .5, 1.)

    def test_native(self):
        row = ["local", "c"*64, "d"*64, "0", "1e-14", "1e-15", "1e-15", "1e-13"]
        self.assertEqual(native(row, "local", "c"*64)["final"], "d"*64)
        with self.assertRaisesRegex(ValueError, "Local identity"):
            native(row, "local", "b"*64)
