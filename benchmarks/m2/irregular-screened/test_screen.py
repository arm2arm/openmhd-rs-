"""Deterministic controls before the four held-out comparisons."""

import unittest
import numpy as np

from attribute import losses, masks
from audit_screen import compare, reconstruct
from m2c_reduce_localized_refinement import DIVERGENCES
from joint import Operators, TOL
from m2b_periodic_geometry import generators, irregular
from screen import Screen, delivered


class Energy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = Operators(irregular(4, generators(4, True)))
        cls.mean = np.array([.3, -.2, .4])
        cls.initial = np.random.default_rng(20261220).normal(size=(len(cls.ops.v), 3))
        cls.initial[:, 2] = cls.mean[2]
        cls.initial.setflags(write=False)
        cls.problem = Screen(cls.ops, cls.initial, cls.mean)

    def test_constant(self):
        field = np.tile(self.mean, (len(self.ops.v), 1))
        trace, stats = Screen(self.ops, field, self.mean).solve()
        self.assertEqual(stats["iterations"], 0)
        np.testing.assert_array_equal(delivered(self.ops, field, trace), field)
        self.assertFalse(trace.any())

    def test_axial_and_paired(self):
        p = self.problem
        f = np.sin(np.arange(len(p.factor))+.5)
        b = delivered(self.ops, self.initial, f)
        replayed, _ = reconstruct(self.ops, self.initial, f)
        np.testing.assert_array_equal(replayed, b)
        inc = b - self.initial
        np.testing.assert_array_equal(b[:, 2], self.initial[:, 2])
        np.testing.assert_allclose(inc.ravel(), p.c @ f, rtol=0., atol=TOL)
        self.assertLess(max(abs(self.ops.v @ inc)), TOL)

    def test_full_energy_and_derivative(self):
        p = self.problem
        x = .02*np.sin(np.arange(len(p.factor))+.5)
        u = np.cos(np.arange(len(x))*.43)
        u /= np.linalg.norm(u)
        energy, grad = p.evaluate(x)
        b = delivered(self.ops, self.initial, p.factor*x)
        q = self.ops.apply(b, self.ops.limiter(b))
        expected = p.v @ np.sum((b-self.initial)**2 + p.ell2*q**2, axis=1)/(2*p.s2)
        self.assertLess(abs(energy-expected), TOL)
        step = 1.e-6
        numeric = (p.evaluate(x+step*u)[0]-p.evaluate(x-step*u)[0])/(2*step)
        self.assertLess(abs(numeric-grad@u)/max(1., abs(numeric)), 1.e-6)

    def test_actual_solve(self):
        f, stats = self.problem.solve()
        self.assertLess(stats["final"], stats["initial"])
        self.assertTrue(np.all(np.isfinite(delivered(self.ops, self.initial, f))))

    def test_directional_cost_at_exact_matches(self):
        mesh = dict(left=np.array([0, 1, 2]), right=np.array([1, 2, 3]))
        sampled = np.zeros((4, 3))
        sampled[1, 2] = 1.
        groups = masks(mesh, sampled)
        np.testing.assert_array_equal(groups["adjacent"], [True, False, True, False])
        base = np.tile(self.mean, (4, 1))
        field = base.copy()
        field[:, 0] += 1.
        result = losses(np.ones(4)/4, sampled, base, field, groups)
        self.assertAlmostEqual(result["total"]["right_slope"], .75)
        self.assertAlmostEqual(result["total"]["physical_l1_change"], (.75+(np.sqrt(2.)-1.)/4))
        with self.assertRaises(ValueError):
            losses(np.ones(4)/4, sampled, base, field, dict(groups, overlap=groups["other"]))

    def test_strict_comparisons(self):
        a = dict(physical_l1=.4, rms=dict.fromkeys(DIVERGENCES, .5))
        b = dict(physical_l1=.1, rms=dict(zip(DIVERGENCES, [.49, .5, .6])))
        self.assertEqual(compare(a, b)["decreases"], 1)
        self.assertEqual(compare(a, b)["adjacent_physical_order"], 2.)

    def test_invalid(self):
        for value in (np.nan, .401):
            field = self.initial.copy()
            field[0, 2] = value
            with self.assertRaises(ValueError):
                Screen(self.ops, field, self.mean)
        for trace in (self.ops.mass[:-1], np.full_like(self.ops.mass, np.inf)):
            with self.assertRaises(ValueError):
                delivered(self.ops, self.initial, trace)


if __name__ == "__main__":
    unittest.main()
