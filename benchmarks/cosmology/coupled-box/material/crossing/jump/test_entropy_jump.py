"""Analytic controls for the additional entropy restriction."""
import math
from pathlib import Path
import sys
import unittest

from entropy_jump import check


COLLISION = Path(__file__).resolve().parent.parent.parent/"collision"
if (COLLISION/"front.py").is_file():
    sys.path.insert(0, str(COLLISION))
import front


R = 16/7
P = 57/20


def gas(rho, pressure, velocity=0.):
    return rho, pressure, pressure/rho**(5/3), velocity


def single(r=R, boost=0.):
    # Shock moving to the right, with both velocities in the outward basis.
    return front.jump([gas(r, P, boost)]*2, [gas(1., 3/5, boost-9/8)]*2)


class EntropyJump(unittest.TestCase):
    def test_mach_two(self):
        for boost in (0., -3., 9/8):
            row = check(single(boost=boost))
            self.assertEqual(row["status"], "overlap")
            for r in row["common_density_ratio"]:
                self.assertAlmostEqual(r, R)
            for k in row["required_entropy_ratio"]:
                self.assertAlmostEqual(k, (19/4)/R**(5/3))

    def test_entropy_disjoint(self):
        # The independent density and velocity intervals overlap. Even
        # r=3 would require Kd/Ku >= 11 / 3^(5/3), greater than 1.2.
        downstream = [gas(r, k*r**(5/3)) for r, k in ((3., 1.15), (3.9, 1.2))]
        jump = front.jump(downstream, [gas(1., 1., -math.sqrt(5))]*2)
        self.assertEqual(jump["reason"], "possible")
        row = check(jump)
        self.assertEqual(row["status"], "entropy_disjoint")
        self.assertAlmostEqual(row["entropy_ratio"][1], 1.2)
        self.assertAlmostEqual(row["required_entropy_ratio"][0], 11/3**(5/3))

    def test_density_disjoint(self):
        row = check(single(2.4))
        self.assertEqual(row["status"], "density_disjoint")
        self.assertIsNone(row["common_density_ratio"])
        self.assertIsNone(row["required_entropy_ratio"])
        self.assertFalse(row["density_guard_only"])

    def test_density_guard(self):
        for sign in (-1, 1):
            row = check(single(R*(1+sign*5e-13)))
            self.assertTrue(row["density_guard_only"])
            lo, hi = row["common_density_ratio"]
            self.assertLess(lo, hi)
            self.assertEqual(row["status"], "overlap")
            self.assertEqual(check(single(R*(1+sign*2e-12)))["status"], "density_disjoint")

    def test_entropy_guard(self):
        # Keep r_min fixed. Vary only the upper entropy of an actual
        # two-point flank whose pressure brackets the Mach-two value.
        for gap, status in ((5e-13, "overlap"), (2e-12, "entropy_disjoint")):
            d = [gas(R, .7*R**(5/3)), gas(R*1.08, P*1.08**(5/3)/(1+gap))]
            jump = front.jump(d, [gas(1., 3/5, -9/8)]*2)
            self.assertEqual(jump["reason"], "possible")
            row = check(jump)
            self.assertEqual(row["status"], status)
            self.assertGreater(row["required_entropy_ratio"][0], row["entropy_ratio"][1])

    def test_invalid(self):
        for val in ([1., 0.], [0., 1.], [1., math.inf], [math.nan, 2.], [True, 1.], [], None):
            jump = single()
            jump["flanks"]["upstream"]["rho"] = val
            with self.assertRaises(ValueError):
                check(jump)
        for bad in (None, {}, dict(single(), flanks={}), dict(single(), reason="no_separated_flanks"),
                    dict(single(), velocity_ok=False), dict(single(), density_ratio=[1., 1.]),
                    dict(single(), predicted_density_ratio=[0., 4.])):
            with self.assertRaises(ValueError):
                check(bad)
        jump = single()
        jump["flanks"]["downstream"]["p"] = [1e30]*2  # r rounds to the pole at four
        with self.assertRaises(ValueError):
            check(jump)


if __name__ == "__main__":
    unittest.main()
