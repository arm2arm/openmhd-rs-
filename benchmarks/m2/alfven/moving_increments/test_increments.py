"""Independent synthetic controls for the W40 projected stages and moving functional."""
import cmath
from copy import deepcopy
import math
import unittest

import numpy as np

from projection import (E1, E2, Frame, allocate, contributions, harmonic, interval, motion,
                        point, projector, signed_sum, words)
from measure import reduce_rows


def example():
    i = np.arange(512)
    points = np.column_stack((i/512., (3*i % 17)/17., (2*i % 29)/29.))
    shifted = points + .001*np.sin(points)
    x = [.8*points, .8*shifted]
    w = [(1.+.25*np.cos(i))/512., (1.+.25*np.cos(i+1.))/512.]
    rng = np.random.default_rng(815)
    dt = .00001
    state = np.zeros((512, 12))
    rates = rng.normal(0., .02, (2, 512, 30))
    rates[:, :, 24:27] = sum(rates[:, :, j:j+3] for j in (12, 15, 18, 21))
    rates[:, :, 27:] *= dt
    initial = np.array([point(p, 0., 0)["potential"] for p in x[0]])
    final = np.array([point(p, dt, 0)["potential"] for p in x[1]])
    state[:, 5:8] = initial
    old = Frame("travelling-0", 0., x[0], w[0], state, initial)
    expected = initial + .5*dt*rates[:, :, 24:27].sum(axis=0) + .5*rates[0, :, 27:] + rates[1, :, 27:]
    star = initial+dt*rates[0, :, 24:27]+rates[0, :, 27:]
    accepted = state.copy()
    accepted[:, 5:8] = expected
    new = Frame("travelling-0", dt, x[1], w[1], accepted, final)
    row = interval(old, new, star, dt, *rates)
    return dict(first=0, last=9, dt=dt, **row), old, new, rates


class Increments(unittest.TestCase):
    def test_centered_mode_and_gauge(self):
        ref = np.array([1., 1j, -1., -1j])
        data = np.outer(ref.imag, E2)-np.outer(ref.real, E1)
        projection = projector(np.array([1., 3., 1., 4.]), ref)
        self.assertAlmostEqual(projection(data), -1j)
        self.assertAlmostEqual(projection(data+[.75, -.25, 1.]), -1j)
        with self.assertRaisesRegex(ValueError, "power"):
            projector(np.ones(4), np.ones(4))

    def test_motion_both_orders_and_time_rotation(self):
        row, old, new, _ = example()
        change, start = motion(old.c, row["mixed"])
        self.assertAlmostEqual(start-old.c, signed_sum(change.values()))
        self.assertGreater(abs(change["rotation"]), 1.e-6)
        self.assertGreater(abs(change["centroid"]), 1.e-6)
        self.assertGreater(abs(change["volume"]), 1.e-10)
        before = projector(old.volume, harmonic(new.exact(old.time)))(old.a)
        after = projector(new.volume, harmonic(new.exact(old.time)))(old.a)
        self.assertAlmostEqual(change["volume"], (after-before)/2.)
        fixed = [words(old.c)]*4
        self.assertTrue(all(v == 0 for v in motion(old.c, fixed)[0].values()))

    def test_weighted_stages_and_sensitivity(self):
        row, old, new, rates = example()
        terms, by_stage, _ = contributions(row, row["dt"])
        self.assertAlmostEqual(by_stage["old"]["screen"], .5*new.apply(rates[0, :, 27:]))
        self.assertAlmostEqual(by_stage["star"]["screen"], new.apply(rates[1, :, 27:]))
        self.assertAlmostEqual(terms["donor"], .5*row["dt"]*new.apply(rates[:, :, 21:24].sum(axis=0)))
        self.assertAlmostEqual(signed_sum(terms.values()), new.c-old.c)
        result = reduce_rows([row], [[0, 9, row["dt"]]], False)
        self.assertEqual(result["sensitive"], dict(omit=1, double=1))
        self.assertAlmostEqual(result["budget"]["gain"], abs(new.c)-abs(old.c))

    def test_branch_crossing_and_zero_change(self):
        a, b = cmath.exp(3.1j), 1.125*cmath.exp(-3.1j)
        amounts = allocate(a, b, {"one": .75*(b-a), "two": .25*(b-a)})
        self.assertAlmostEqual(amounts["one"][0], .75*.125)
        self.assertAlmostEqual(amounts["two"][1], .25*(math.tau-6.2))
        cancellation = allocate(1., 1., {"one": 1.+2j, "two": -1.-2j})
        self.assertEqual(cancellation["two"], (-1., -2.))
        self.assertIsNone(allocate(0., 0., {"zero": 0j}))
        self.assertIsNone(allocate(1., -1., {"reversal": -2.}))

    def test_corrupted_terms_and_clock(self):
        row, _, _, _ = example()
        for key in ("screen", "guide", "electromotive", "raw"):
            changed = deepcopy(row)
            changed["star"][key][1] += .01
            with self.assertRaises(ValueError):
                contributions(changed, row["dt"])
        with self.assertRaisesRegex(ValueError, "clock"):
            reduce_rows([row], [[0, 8, row["dt"]]], False)
        row["predictor"][0] += .01
        with self.assertRaisesRegex(ValueError, "predictor"):
            contributions(row, row["dt"])


if __name__ == "__main__":
    unittest.main()
