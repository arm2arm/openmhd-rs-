"""Control branch choices, limiter transpose and the full trace gradient."""

from types import SimpleNamespace
import unittest

import numpy as np

from feasibility import Problem
from joint import Operators, TOL
from m2b_periodic_geometry import generators, irregular
from nonlinear import Limited, Nonlinear, selections
from run_nonlinear import component
from verify_nonlinear import verify_component


class ActiveLimiter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = Operators(irregular(4, generators(4, True)))
        rng = np.random.default_rng(20261220)
        cls.field, cls.direction, cls.target = rng.normal(size=(3, len(cls.ops.v), 3))

    def test_tied_faces_extrema_and_zero(self):
        edges = SimpleNamespace(owner=np.array([0, 0, 1, 2]), peer=np.array([2, 1, 0, 0]))
        field = np.repeat(np.array([[0.], [1.], [1.]]), 3, axis=1)
        shifts = np.repeat(np.array([[2.], [2.], [1.], [0.]]), 3, axis=1)
        alpha, face, chosen = selections(edges, field, shifts)
        np.testing.assert_array_equal(alpha[:, 0], [.5, 0., 1.])
        np.testing.assert_array_equal(face[:, 0], [0, 2, 4])
        np.testing.assert_array_equal(chosen[:, 0], [1, 1, 2])
        shifts[:2] = 1.
        unchanged, which, _ = selections(edges, field, shifts)
        self.assertEqual((unchanged[0, 0], which[0, 0]), (1., 4))

    def test_constant_component(self):
        b = self.field.copy()
        b[:, 2] = 0.4
        model = Limited(self.ops, b)
        self.assertTrue(np.all(model.alpha[:, 2] == 1.))
        self.assertTrue(np.isfinite(model.adjoint(model.value)).all())
        np.testing.assert_array_equal(model.alpha, self.ops.limiter(b))

    def test_vertical_words_and_weights(self):
        v = np.array([.25, .75])
        b = np.array([[0., 0., 1.4], [0., 0., .4]])
        result = component(v, b)
        self.assertAlmostEqual(result["rms"], .5)
        self.assertAlmostEqual(result["maximum"], 1.)
        verify_component(v, b, result)
        with self.assertRaisesRegex(ValueError, "vertical"):
            verify_component(v[::-1], b, result)
        with self.assertRaisesRegex(ValueError, "vertical"):
            verify_component(v, b, dict(result, z_sha256="0"*64))

    def test_piecewise_transpose(self):
        ops, b, d = self.ops, self.field, self.direction
        model = Limited(ops, b)
        self.assertTrue(np.any((model.alpha > 0) & (model.alpha < 1)))
        np.testing.assert_array_equal(model.alpha, ops.limiter(b))
        step = 1.e-7
        left, right = (Limited(ops, b + sign*step*d) for sign in (-1, 1))
        for probe in (left, right):
            np.testing.assert_array_equal(probe.face, model.face)
            np.testing.assert_array_equal(probe.chosen, model.chosen)
        numeric = (right.value-left.value)/(2*step)
        for dual in self.target.T:
            lhs = np.sum(ops.v * dual * numeric)
            rhs = ops.dot(model.adjoint(dual), d)
            self.assertLess(abs(lhs-rhs)/max(1., abs(rhs)), 5.e-7)
        frozen = ops.apply(d, model.alpha)[:, 2]
        self.assertGreater(max(abs(numeric-frozen)), 1.e-6)

    def test_full_objective(self):
        problem = Nonlinear(self.ops, self.field, self.target, [.5, .4, .3])
        x = .02*np.sin(np.arange(len(problem.factor))+.5)
        direction = np.cos(np.arange(len(problem.factor))*.43)
        direction /= np.linalg.norm(direction)
        step = 1.e-6
        plus, _ = problem.objective(x + step*direction)
        minus, _ = problem.objective(x - step*direction)
        loss, g = problem.objective(x)
        self.assertGreater(loss, Problem.objective(problem, x)[0] + TOL)
        exact = g @ direction
        self.assertLess(abs((plus-minus)/(2*step)-exact)/max(1., abs(exact)), 1.e-6)


if __name__ == "__main__":
    unittest.main()
