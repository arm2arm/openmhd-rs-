"""Run each method separately on REANA with restrict.py and the two archived modules."""
import unittest

import numpy as np
from restrict import describe, p, project


class Restriction(unittest.TestCase):
    def test_constant(self):
        x = np.linspace(0, 1, 257)
        v = np.full(256, -2.)
        m = np.full(256, p.PART/256)
        values, primal, center, edge, budget = project(x, m, v, v*v/2 + 0.125, 64)
        np.testing.assert_array_equal(values[0], x[::4])
        np.testing.assert_allclose(values[2], 0.125*p.PART/64)
        for u in (primal, center, edge):
            np.testing.assert_array_equal(u, -2.)
        self.assertAlmostEqual(budget["dual_variance"], 0.)

    def test_pulse(self):
        x = np.linspace(0, 1, 257)
        v = np.zeros(256)
        v[-1] = 4.
        m = np.full(256, p.PART/256)
        values, primal, center, edge, budget = project(x, m, v, v*v/2 + 0.125, 64)
        np.testing.assert_array_equal(np.flatnonzero(primal), [63])
        np.testing.assert_array_equal(np.flatnonzero(edge), [0])
        np.testing.assert_allclose(center[[0, -1]], [0.5, 0.5])
        self.assertAlmostEqual(budget["dual_variance"], (8.-2.)*m[0])
        self.assertAlmostEqual(values[2].sum(), 0.125*p.PART)

    def test_front(self):
        x = np.linspace(0, 1, 257)
        m = np.full(256, p.PART/256)
        v = np.zeros(256)
        v[48:128] = -1.
        v[128:208] = 1.
        values, primal, center, _, _ = project(x, m, v, v*v/2 + 0.125, 64)
        for u in (primal, center):
            data, _ = describe(values, u, dict(front_mass=0.375, front_place=0.1875))
            self.assertAlmostEqual(data["mean"]["signed"], 0.)
            self.assertAlmostEqual(data["mean"]["mass_offset"], 0.)
            self.assertEqual(data["sides"]["plus"], data["sides"]["minus"])
        self.assertAlmostEqual(data["sides"]["plus"]["rise"]["mass"], 2.2/32)


if __name__ == "__main__":
    unittest.main()
