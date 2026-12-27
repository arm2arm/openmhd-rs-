"""Synthetic simultaneous-state controls, each run separately on REANA."""
import math
import sys
import unittest

import states as s
if (s.HERE.parents[2]/"collision/front.py").exists():
    sys.path.insert(0, str(s.HERE.parents[2]/"collision"))
import front


def exact(rho=1., p=.6, shift=0.):
    """Mach 2 in the upstream rest frame for gamma 5/3."""
    def row(r, pressure, velocity):
        return r, pressure, pressure/r**(5/3), velocity
    u = row(rho, p, shift)
    d = row(rho*16/7, p*19/4, shift+9/8*math.sqrt(5*p/(3*rho)))
    return front.jump((d, d), (u, u))


class States(unittest.TestCase):
    def test_exact_mach_two(self):
        item = s.assess(exact())
        self.assertEqual((item["prior"], item["status"]), ("overlap", "witness"))
        self.assertLess(item["witness"]["max_residual"], 1e-12)
        self.assertAlmostEqual(item["witness"]["downstream"]["q"], 9/8)

    def test_units_and_velocity_offset(self):
        for density, pressure in ((1., .6), (10., .002), (.01, 2.)):
            for offset in (0., -3., 1.):
                item = s.assess(exact(density, pressure, offset))
                self.assertEqual(item["status"], "witness")
                self.assertAlmostEqual(item["witness"]["upstream"]["q"], offset)
                self.assertAlmostEqual(item["witness"]["downstream"]["rho"], 16*density/7)

    def test_overlapping_ratios_without_an_eos_state(self):
        # The ratios are exact. Both absolute entropy ranges contradict p/rho^gamma.
        jump = exact()
        for flank in jump["flanks"].values():
            flank["k"] = [2*x for x in flank["k"]]
        self.assertEqual(s.check(jump)["status"], "overlap")
        self.assertEqual(s.assess(jump)["status"], "excluded")

    def test_velocity_exclusion(self):
        boxes = exact()["flanks"]
        boxes["downstream"]["q"] = [1., 1.]
        self.assertEqual(s.solve(boxes)["status"], "excluded")

    def test_projection(self):
        self.assertIsNone(s.eliminate((0., 1.), [(1., 0., 1.), (1., 2., 3.)]))
        self.assertIsNone(s.eliminate((2., 3.), [(0., 1., 1.), (1., 0., 0.)]))
        self.assertEqual(s.eliminate((0., 3.), [(0., 1., 1.), (1., 0., 0.)]), (1., 1.))

    def test_budget_is_inconclusive(self):
        boxes = exact()["flanks"]
        boxes["downstream"]["p"] = [1.2, 4.8]
        for kwargs in (dict(limit=1), dict(depth=0)):
            self.assertEqual(s.solve(boxes, **kwargs)["status"], "undecided")
        self.assertEqual(s.solve(boxes)["status"], "witness")

    def test_preserve_disjoint_and_missing(self):
        self.assertEqual(s.assess({"reason": "no_drop"})["status"], "no_drop")
        jump = exact()
        jump["flanks"]["downstream"]["k"] = [.61, .61]
        self.assertEqual(s.assess(jump)["status"], "entropy_disjoint")
        jump["joint"] = "overlap"
        with self.assertRaises(ValueError):
            s.assess(jump)

    def test_invalid_inputs(self):
        for name, pair in (("p", [math.nan, 3.]), ("q", [0., 1.]), ("rho", [2., 1.]),
                           ("k", [0., .6]), ("p", [.5, 1.])):
            boxes = exact()["flanks"]
            boxes["downstream"][name] = pair
            with self.assertRaises(ValueError):
                s.solve(boxes)
        with self.assertRaises(ValueError):
            s.solve(exact()["flanks"], limit=False)


if __name__ == "__main__":
    unittest.main()
