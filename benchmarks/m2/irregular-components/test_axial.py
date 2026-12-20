"""Check the restricted gradient and rejection of altered field records."""

import unittest
import numpy as np

from axial import Axial, BACKGROUND, project, require_axial
from joint import Operators
from m2b_periodic_geometry import generators, irregular


class AxialChecks(unittest.TestCase):
    def test_components(self):
        field = np.tile(BACKGROUND, (5, 1))
        trace = project(np.arange(12, dtype=float)).reshape(-1, 3)
        require_axial(trace, field)
        for k in (0, 1):
            broken = trace.copy()
            broken[1, k] = 1.e-16
            with self.assertRaises(ValueError):
                require_axial(broken, field)
        field[2, 2] = np.nextafter(field[2, 2], 0.)
        with self.assertRaises(ValueError):
            require_axial(trace, field)

    def test_axial_gradient(self):
        ops = Operators(irregular(4, generators(4, True)))
        rng = np.random.default_rng(20261220)
        initial, target = rng.normal(size=(2, len(ops.v), 3))
        initial[:, 2] = target[:, 2] = BACKGROUND[2]
        model = Axial(ops, initial, target, [.5, .4, .3])
        x = .02*np.sin(np.arange(len(model.factor))+.5)
        direction = project(np.cos(np.arange(len(x))*.43))
        direction /= np.linalg.norm(direction)
        value, grad = model.objective(x)
        self.assertEqual(value, model.objective(project(x))[0])
        np.testing.assert_array_equal(grad, project(grad))
        step = 1.e-6
        left, right = (model.objective(x+sign*step*direction)[0] for sign in (-1, 1))
        exact = grad @ direction
        self.assertGreater(abs(exact), 1.e-8)
        self.assertLess(abs((right-left)/(2*step)-exact)/max(1., abs(exact)), 1.e-6)
        trial = (model.factor*project(x)).reshape(-1, 3)
        require_axial(trial, initial+ops.curl(trial))


if __name__ == "__main__":
    unittest.main()
