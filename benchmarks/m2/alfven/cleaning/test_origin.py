"""Deterministic controls for lifted motion and volume-weighted frame reconstruction."""
from copy import deepcopy
import math
import unittest

from origin import TICKS, audit, means, shift


class OriginTests(unittest.TestCase):
    def setUp(self):
        old = means([.25, .75], [[.5, 1., 0., 0.], [.5, 0., 0., 0.]])
        pred = means([.5, .5], [[.375, .75, 0., 0.], [.625, 0., 0., 0.]])
        self.rows = [[0, TICKS//2, .125, old, pred], [TICKS//2, TICKS, .125, old, pred]]
        self.steps = [r[:2] for r in self.rows]
        self.clock = dict(start=.25, duration=.25, ticks=TICKS)
        self.opening = (.25, (.875, 0., .5, 2, 0, -1))
        self.end = (.5, (.0625, 0., .5, 3, 0, -1))

    def test_controlled_heun_shift_and_wrong_weights(self):
        result = audit(self.opening, self.end, self.rows, self.clock, self.steps)
        self.assertEqual(result["crossings"], 1)
        self.assertEqual(result["axes"][0]["error"], 0.)
        self.assertTrue(all(result["distinguishes"].values()))

    def test_equal_and_opposite_mass_biases_are_invisible_at_endpoint(self):
        # The first synthetic pair has volume means 1/2 and 1, but mass
        # means 1 and 1/2. Their two Heun averages coincide exactly.
        pred = means([.5, .5], [[.25, .5, 0., 0.], [.75, 0., 0., 0.]])
        for row in self.rows:
            row[4] = pred
        result = audit(self.opening, self.end, self.rows, self.clock, self.steps)
        self.assertEqual(result["distinguishes"], {"initial_only": True, "mass_weighted": False})

    def test_wrong_winding_tiny_coordinate_change_and_order(self):
        for index, value in ((3, 2), (0, math.nextafter(.0625, 1.)), (1, -0.)):
            changed = list(self.end[1])
            changed[index] = value
            with self.assertRaisesRegex(ValueError, "exact terminal"):
                audit(self.opening, (.5, changed), self.rows, self.clock, self.steps)
        for case in ("order", "tick", "dt", "predicted", "unchecked"):
            with self.subTest(case=case), self.assertRaises(ValueError):
                rows = deepcopy(self.rows)
                if case == "order":
                    rows.reverse()
                elif case == "tick":
                    rows[0][1] -= 1
                elif case == "dt":
                    rows[0][2] *= 2
                elif case == "predicted":
                    rows[1][4] = rows[1][3]
                else:
                    rows[1][4][1][0] = .75
                audit(self.opening, self.end, rows, self.clock, self.steps)

    def test_wrap_and_failure_limits(self):
        self.assertEqual(shift(.125, 3, -.25), (.875, 2))
        self.assertEqual(shift(.75, -1, .25), (0., 0))
        self.assertEqual(shift(0., 0, -2.**-56), (0., 0))
        for delta in (1., -1., math.nan):
            with self.assertRaises(ValueError):
                shift(.5, 0, delta)
        with self.assertRaisesRegex(ValueError, "winding"):
            shift(.75, (1 << 63)-1, .25)

    def test_invalid_gas_and_volume(self):
        for volume, mass in ((0., 1.), (1., 0.), (1., math.inf), (-1., 1.), (.5, 1.)):
            with self.assertRaises(ValueError):
                means([volume], [[mass, 0., 0., 0.]])


if __name__ == "__main__":
    unittest.main()
