"""Direct solve, stage independence, malformed input and constant-field controls."""
import unittest
from unittest.mock import patch

import numpy as np

from advective import GUIDE
from direct import direct, materialize, measure, Operators, step
from screen import Curl
from test_donor import grid
from test_physical_flux import state
from test_screen import direct_problem


class DirectTests(unittest.TestCase):
    def test_component_major_matches_independent_cell_blocks(self):
        op, _, rates, source = direct_problem()
        for h in (.125, .0625):
            z, residual, rhs = direct(op, source[:, 6:], h)
            np.testing.assert_allclose(z, rates[:, 27:]*(h/.125), rtol=0., atol=3e-16)
            self.assertLess(residual, 1.e-13)
            self.assertGreater(rhs, 0.)

    def test_below_floor_and_bad_input(self):
        op, _, _, source = direct_problem()
        for scale in (0., 1.e-40):
            values, _, _ = direct(op, scale*source[:, 6:], .25)
            self.assertFalse(values.any())
        for h in (0., -1., float("nan")):
            with self.assertRaises(ValueError):
                direct(op, source[:, 6:], h)
        with self.assertRaises(ValueError):
            direct(Curl(np.zeros_like(op.g), op.volume), source[:, 6:], .25)
        with self.assertRaises(ValueError):
            direct(Curl(op.g, -op.volume), source[:, 6:], .25)

    def test_reject_incorrect_solve(self):
        op, _, _, source = direct_problem()
        with patch("numpy.linalg.solve", return_value=np.zeros(3*len(op.volume))), self.assertRaises(ValueError):
            direct(op, source[:, 6:], .125)

    def test_reconstruct_star_before_second_evaluation(self):
        op, data, _, _ = direct_problem()
        mesh = Operators(op, None, None, None)
        gas = data[:, :5].copy()
        gas[:, 0] = 4.
        shape = (len(gas), 3)
        seen = []

        def observe(mesh, points, stage, origin, reference, h):
            seen.append((h, stage.copy()))
            a = len(seen)
            return np.full(shape, a), np.full(len(gas), -a), np.full(shape, 3.*h), {}

        before = (mesh, None, data[:, :9], None)
        after = (mesh, None, None)
        with patch("direct.rate", side_effect=observe):
            _, star, end, _, _, _, _ = step(.125, before, after, gas, GUIDE)
        self.assertEqual([x[0] for x in seen], [.125, .0625])
        self.assertTrue(np.array_equal(seen[1][1][:, :5], gas))
        self.assertTrue(np.array_equal(seen[1][1][:, 5:8], star[0]))
        self.assertTrue(np.array_equal(seen[1][1][:, 9:], star[2]))
        np.testing.assert_allclose(star[0], data[:, 5:8]+.5, atol=1e-15, rtol=0.)
        np.testing.assert_allclose(end[0], data[:, 5:8]+.5625, atol=1e-15, rtol=0.)
        np.testing.assert_array_equal(end[1], np.full(len(gas), -.1875))
        with self.assertRaises(ValueError):
            materialize(op, data, star[0], star[1])

    def test_constant_moving_guide_and_bad_endpoint(self):
        args = grid(8)
        points, volume, boost = args[0], args[2], args[4]
        mesh = Operators.build(*args)
        gas = state(volume, np.tile(boost, (512, 1)), np.tile(GUIDE, (512, 1)))
        before = (mesh, points, gas[:, :9], np.zeros(3))
        dt = 2.**-15
        after = (mesh, points, dt*boost)
        _, forecast, end, *_ = step(dt, before, after, gas[:, :5], boost)
        for stage in (forecast, end):
            measure(stage, gas)
            for column in (5, 8, 11):
                bad = gas.copy()
                bad[1, column] += 1.e-9
                with self.assertRaises(ValueError):
                    measure(stage, bad)


if __name__ == "__main__":
    unittest.main()
