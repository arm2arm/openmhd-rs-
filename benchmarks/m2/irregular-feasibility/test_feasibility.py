"""Synthetic tests for the trace map, objective and decision boundaries."""

from hashlib import sha256
import unittest

import numpy as np

from feasibility import Problem
from joint import Operators, TOL
from m2b_periodic_geometry import generators, irregular
from m2c_reduce_localized_refinement import DIVERGENCES
from run_witness import compare
from verify_witness import load_trace


class FullTrace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mesh = irregular(4, generators(4, True))
        cls.ops = Operators(cls.mesh)
        x = np.arange(3*len(cls.ops.v)).reshape(-1, 3)
        cls.problem = Problem(cls.ops, np.sin(x*.71), np.cos(x*.17), [.4, .5])

    def test_sparse_maps_and_constants(self):
        p = self.problem
        self.assertLessEqual(max(p.audit(self.ops).values()), TOL)
        trace = np.tile([0.3, -0.2, 0.4], len(self.ops.mass))
        field = np.tile([0.2, 0.1, 0.9], len(self.ops.v))
        self.assertLessEqual(max(abs(p.c @ trace)), TOL)
        self.assertLessEqual(max(abs(p.d @ field)), TOL)

    def test_reversed_incidence(self):
        m = self.mesh
        reverse = dict(m, left=m["right"], right=m["left"], normal=-m["normal"],
                       image=-m["image"], face=m["face"]-m["image"])
        p = self.problem
        other = Problem(Operators(reverse), p.initial, p.target, p.limits)
        x = np.cos(np.arange(len(p.factor)))
        self.assertLessEqual(max(abs((p.c-other.c) @ x)), TOL)
        self.assertLessEqual(max(abs((p.d-other.d) @ p.initial.ravel())), TOL)

    def test_objective_gradient(self):
        p = self.problem
        x = .02*np.sin(np.arange(len(p.factor))+.5)
        direction = np.cos(np.arange(len(p.factor))*.43)
        direction /= np.linalg.norm(direction)
        step = 1.e-5
        plus, _ = p.objective(x + step*direction)
        minus, _ = p.objective(x - step*direction)
        _, g = p.objective(x)
        exact = g @ direction
        self.assertLess(abs((plus-minus)/(2*step)-exact)/max(1., abs(exact)), 1.e-7)

    def test_independent_limiter_and_strict_caps(self):
        caps = dict.fromkeys(DIVERGENCES, 1.)
        initial = dict(physical_l1=.5)
        row = dict(physical_l1=.4, rms=dict(cell_ls=.9, face_mean=.9, face_limited=1.1))
        decision = compare(row, initial, caps, .01)
        self.assertTrue(decision["witnessed"])
        self.assertFalse(decision["limited_below_cap"])
        self.assertFalse(compare(row, initial, caps, .06)["witnessed"])
        row["rms"]["cell_ls"] = 1.
        self.assertFalse(compare(row, initial, caps, .01)["witnessed"])

    def test_trace_integrity(self):
        raw = bytes(24)
        digest = sha256(raw).hexdigest()
        self.assertEqual(load_trace(raw, digest, 1).shape, (1, 3))
        with self.assertRaisesRegex(ValueError, "trace bytes"):
            load_trace(raw[:-1] + b"x", digest, 1)
        with self.assertRaisesRegex(ValueError, "trace bytes"):
            load_trace(raw, digest, 2)


if __name__ == "__main__":
    unittest.main()
