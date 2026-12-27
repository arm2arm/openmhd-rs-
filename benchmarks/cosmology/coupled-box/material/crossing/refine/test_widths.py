"""Flat standard-library controls for fixed physical support on a material sheet."""
from collections import namedtuple
import math
import unittest

import widths as w


Layer = namedtuple("Layer", "x m p q")


def collision():
    gas = []
    for i in range(16):
        rho, p = (16/7, 57/20) if 4 <= i < 12 else (1., 3/5)
        q = 9/8 if i < 4 else (-9/8 if i > 12 else 0.)
        gas.append(Layer(i/16, rho/16, p, q))
    return gas


class Widths(unittest.TestCase):
    def test_partial_overlap(self):
        gas = [Layer(0., .5, 1., -2.), Layer(.5, 1.5, 9., 2.)]
        rho, p, q, eos, log = w.integrate(gas, .25, .75)
        self.assertAlmostEqual(rho, 2.)
        self.assertAlmostEqual(p, 5.)
        self.assertAlmostEqual(q, 1.)
        self.assertAlmostEqual(eos, 5/2**(5/3))
        self.assertAlmostEqual(log, (9/3**(5/3))**.75)
        with self.assertRaises(ValueError):
            w.integrate(gas, -.01, .5)
        with self.assertRaises(ValueError):
            w.integrate(gas, .6, .6)

    def test_linear_momentum(self):
        gas = [Layer(0., .5, 1., -1.), Layer(.5, 1.5, 9., 3.)]
        # q = -1+8x on the first layer and 7-8x on the second.
        self.assertAlmostEqual(w.integrate(gas, .125, .25)[2], .5)
        self.assertAlmostEqual(w.integrate(gas, .75, 1.)[2], 0.)
        # [.25,.5] has mass .25 and mean q=2, [.5,1] mass 1.5 and mean q=1.
        self.assertAlmostEqual(w.integrate(gas, .25, 1.)[2], 2/1.75)
        with self.assertRaises(ValueError):
            w.integrate([gas[0], gas[1]._replace(q=math.nan)], .1, .2)

    def test_fixed_orientation(self):
        gas = collision()
        for sign, ids in ((1, [9, 10, 13, 14]), (-1, [6, 5, 2, 1])):
            site = dict(reason="possible", face=8+sign*4)
            intervals = w.bounds(gas, site, sign)
            self.assertEqual(intervals, [(i/16, (i+1)/16) for i in ids])
            eos, log, delta = w.fixed(gas, intervals, sign)
            self.assertLess(delta, 1e-14)
            w.identical(eos, log)
            self.assertEqual(eos["flanks"]["upstream"]["q"], [-9/8, -9/8])
            self.assertEqual(eos["joint"], "overlap")
            self.assertAlmostEqual(w.compact(eos)[1], 0.)

    def test_nonuniform_entropy(self):
        # Both constituent layers are on K=1. Convex pressure makes the averaged K larger.
        gas = [Layer(0., .25, 1., 0.), Layer(.25, 3., 4**(5/3), 0.)]
        rho, p, q, eos, log = w.integrate(gas, 0., 1.)
        self.assertAlmostEqual(rho, 3.25)
        self.assertAlmostEqual(p, .25+.75*4**(5/3))
        self.assertEqual(q, 0.)
        self.assertAlmostEqual(log, 1.)
        self.assertGreater(eos, log)

    def test_missing_support(self):
        for reason in ("insufficient_cells", "no_drop"):
            self.assertIsNone(w.bounds(collision(), {"reason": reason}, 1))
        self.assertEqual(w.compact(None), ["no_reference_support", None, None])
        with self.assertRaises(ValueError):
            w.bounds(collision(), {"reason": "possible", "face": 10}, 1)
        with self.assertRaises(ValueError):
            w.integrate([Layer(0., .1, 1., 1.), Layer(0., .2, 1., 1.)], 0., .2)
        with self.assertRaises(ValueError):
            w.summarize([])

    def test_pairing_and_gap(self):
        observation = dict(reason="possible", joint="entropy_disjoint", entropy=dict(
            required_entropy_ratio=[1.5, 1.7], entropy_ratio=[1., 1.2], pressure_density_ratio=[2., 3.]))
        score = w.compact(observation)
        self.assertAlmostEqual(score[1], .25)
        self.assertAlmostEqual(score[2], (7/(2*2**(5/3)))/1.2-1)
        missing = w.compact(dict(reason="incompatible_jump", joint="incompatible_jump"))
        rows = []
        for native, fixed in ((score, score), (missing, score), (score, missing)):
            samples = dict(coarse=score)
            for clock in (384, 768):
                samples[f"{clock}_native"] = native
                samples[f"{clock}_eos"] = fixed
                samples[f"{clock}_log"] = missing
            rows.append(dict(samples=samples))
        summary = w.summarize(rows)
        own = summary["groups"]["384_native"]
        self.assertEqual(own["counts"]["incompatible_jump"], 1)
        self.assertEqual(own["gap"]["count"], 2)
        self.assertEqual(summary["paired"]["768_eos_minus_768_native"]["count"], 1)
        self.assertIsNone(summary["paired"]["384_log_minus_384_eos"]["median"])
        self.assertEqual(w.stats([4., 1., 2., None, 3.])["median"], 2.5)

    def test_identity_check(self):
        original = dict(face=4, compatible=False, ratio=[.125, .25], reason="incompatible_jump")
        w.identical(original, dict(original, ratio=[.125, .25+1e-15]))
        for changes in (dict(face=5), dict(compatible=0), dict(reason="possible"),
                        dict(ratio=[.125]), dict(ratio=[.125, math.nan]), dict(extra=3)):
            with self.assertRaises(ValueError):
                w.identical(original, {**original, **changes})


if __name__ == "__main__":
    unittest.main()
