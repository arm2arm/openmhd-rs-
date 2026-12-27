"""Analytic controls for entropy-production moments on moving layers."""

import math
import unittest

import localize as loc


class Localization(unittest.TestCase):
    def test_layer_variance(self):
        edges = [0., .25, .5, .75, 1.]
        one = loc.measure(edges, [10., 0., 0., 4.], 1)
        self.assertEqual((one["amount"], one["peak"], one["center"]), (4., 3, 3/8))
        self.assertAlmostEqual(one["rms"], .25/math.sqrt(12))
        two = loc.measure(edges, [0., 0., 3., 1.], 1)
        self.assertEqual(two["center"], 3/16)
        self.assertAlmostEqual(two["rms"]**2, 3/256 + 1/192)

    def test_reflected_ties(self):
        edges = [0., .125, .5, .875, 1.]
        for sign, index in [(-1, 1), (1, 2)]:
            side = loc.measure(edges, [2.]*4, sign)
            self.assertEqual(side["peak"], index)
            self.assertEqual(side["center"], 5/16)
            # Weight by width to reconstruct a uniform half-interval.
            flat = loc.measure(edges, [1., 3., 3., 1.], sign)
            self.assertEqual(flat["center"], .25)
            self.assertAlmostEqual(flat["rms"], .5/math.sqrt(12))

    def test_zero_amount(self):
        edges = [0., .25, .5, .75, 1.]
        missing = dict(amount=0., center=None, rms=None, peak=None)
        self.assertEqual(loc.measure(edges, [0., 0., 1., 7.], -1), missing)
        self.assertEqual(loc.measure(edges, [1., 7., 0., 0.], 1), missing)
        self.assertEqual(loc.measure(edges, [1e-250, 0., 0., 0.], -1)["center"], 3/8)

    def test_invalid_inputs(self):
        for edges, weights, sign in [
                ([0., .5, 1.], [1., 1.], 0), ([0., .5, 1.], [1., 1.], True),
                ([0., .3, .7, 1.], [1.]*3, 1), ([0., .5, 1.], [1.]*4, -1),
                ([0., .5, 1.], [1., -1.], 1), ([0., .5, 1.], [math.nan, 0.], 1),
                ([0., .5, 2.], [1., 1.], 1), ([0., .6, 1.], [1., 1.], 1),
                ([0., .5, .5, .6, 1.], [1.]*4, 1), ([0., .5, math.inf], [1., 1.], 1)]:
            with self.assertRaises(ValueError):
                loc.measure(edges, weights, sign)

    def test_free_speed(self):
        times = [.012, .04, .053, .119]
        centers = [.03+.72*t for t in times]
        line = loc.fit(times, centers)
        self.assertAlmostEqual(line["speed"], .72)
        self.assertAlmostEqual(line["intercept"], .03)
        self.assertIsNone(loc.fit(times, [centers[0], None, *centers[2:]]))
        with self.assertRaises(ValueError):
            loc.fit([.1, .1], [.2, .3])

    def test_compression_weight(self):
        # The two central layers halve in width. Each has H=1/6.
        r = 2**(2/3)
        gain = 4/(3*(1+r))
        old = [(i/4, 0., .25) for i in range(4)]
        e = [.25*(2/3)**(2/3), .25*r*(1+gain)]
        new = [(x, 0., e[i]) for x, i in zip([0., .375, .5, .625], [0, 1, 1, 0])]
        self.assertEqual(loc.compression_weight(.25, .25, .25, .375, .125), 0.)
        result = loc.pair(old, new, 1, .125)
        self.assertEqual(result["time"], 1/16)
        for side in ("left", "right"):
            self.assertAlmostEqual(result[side]["amount"], .25*math.log1p(gain))
            self.assertEqual(result[side]["center"], 3/32)
        new[1] = (.375, 0., e[1]*1.01)
        with self.assertRaises(ValueError):
            loc.pair(old, new, 1, .125)


if __name__ == "__main__":
    unittest.main()
