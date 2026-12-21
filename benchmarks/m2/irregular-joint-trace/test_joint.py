"""Synthetic paired and orientation controls before the localized measurements."""

import unittest

import numpy as np

from joint import Operators, TOL
from m2b_periodic_geometry import cartesian, generators, irregular


class JointTrace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mesh = irregular(4, generators(4, True))
        cls.ops = Operators(cls.mesh)
        cls.field = np.cos(np.arange(len(cls.ops.v)*3).reshape(-1, 3) + 0.125)
        cls.alpha = cls.ops.limiter(cls.field)

    def test_adjoints(self):
        self.assertLessEqual(max(self.ops.check_adjoint(self.alpha).values()), TOL)

    def test_constants_and_shared_normal_component(self):
        ops = self.ops
        field = np.tile([0.3, -0.2, 0.4], (len(ops.v), 1))
        self.assertLessEqual(np.max(abs(ops.apply(field, ops.limiter(field)))), TOL)
        trace = np.tile([0.1, 0.4, -0.2], (len(ops.l), 1))
        self.assertLessEqual(np.max(abs(ops.curl(trace))), TOL)
        normal = np.cos(ops.area)[:, None] * ops.normal
        self.assertLessEqual(np.max(abs(ops.curl(trace+normal))), TOL)

    def test_cartesian_free_intercept_and_central_trace(self):
        mesh = cartesian(4, generators(4, False))
        ops = Operators(mesh)
        centred = np.zeros_like(ops.v)
        images = self.field.reshape(4, 4, 4, 3)
        for k in range(3):
            values = images[:, :, :, k]
            centred += 2*(np.roll(values, -1, k) - np.roll(values, 1, k)).ravel()
        result = ops.apply(self.field, np.zeros_like(self.field))
        self.assertLessEqual(np.max(abs(result-centred[:, None])), TOL)
        zeros = np.zeros_like(self.field)
        self.assertEqual(ops.step(zeros, ops.limiter(zeros))[2]["length"], 0.)

    def test_reverse_orientation(self):
        mesh = self.mesh
        reverse = dict(mesh, left=mesh["right"], right=mesh["left"], normal=-mesh["normal"],
                       image=-mesh["image"], face=mesh["face"]-mesh["image"])
        other = Operators(reverse)
        alpha = other.limiter(self.field)
        self.assertLessEqual(np.max(abs(alpha-self.alpha)), TOL)
        self.assertLessEqual(np.max(abs(other.step(self.field, alpha)[0]
                                        - self.ops.step(self.field, self.alpha)[0])), TOL)

    def test_frozen_minimum_and_fresh_limiter(self):
        ops = self.ops
        before = ops.apply(self.field, self.alpha)
        new, predicted, _ = ops.step(self.field, self.alpha)
        self.assertLess(ops.dot(predicted, predicted), ops.dot(before, before))
        fresh = ops.apply(new, ops.limiter(new))
        self.assertLessEqual(np.max(abs(fresh[:, :2]-predicted[:, :2])), TOL)
        self.assertGreater(np.max(abs(fresh[:, 2]-predicted[:, 2])), TOL)
        self.assertLessEqual(np.max(abs(np.average(new-self.field, axis=0, weights=ops.v))), TOL)


if __name__ == "__main__":
    unittest.main()
