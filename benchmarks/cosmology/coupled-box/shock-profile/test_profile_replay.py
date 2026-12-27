"""Small analytic controls for the historical profile reader."""

import math
import unittest

from profile_replay import (GAMMA, Gas, candidate, cells, compare, jump, restriction,
                            screen, statistics, timing)


def gas(rho, pressure, v):
    return Gas(rho, pressure, pressure / rho ** GAMMA, v)


def shock(boost=0.):
    # Stationary Mach-two normal shock, upstream sound speed one.
    d = gas(16 / 7, 57 / 20, -7 / 8 + boost)
    u = gas(1., 3 / 5, -2. + boost)
    half = [d] * 4 + [u] * 4
    return [s._replace(v=-s.v) for s in reversed(half)] + half


class TestProfileReplay(unittest.TestCase):
    def test_normal_shock_under_boost_and_reflection(self):
        for speed in (0., -3., 1.25):
            for sign in (-1, 1):
                result = candidate(shock(speed), sign)
                self.assertEqual(result["reason"], "possible")
                self.assertEqual(result["x"], 0.5 + sign * 0.25)
                self.assertAlmostEqual(result["density_ratio"][0], 16 / 7)
                self.assertAlmostEqual(result["predicted_density_ratio"][0], 16 / 7)
                self.assertAlmostEqual(result["predicted_velocity_jump_squared"][1], (9 / 8) ** 2)
        self.assertEqual(screen([(42, shock())])["simultaneous_steps"], [42])

    def test_no_plateau_cannot_be_a_measured_shock(self):
        d, u = shock()[8], shock()[-1]
        profile = [u] * 7 + [d] * 2 + [u] * 7
        self.assertEqual(candidate(profile, 1)["reason"], "insufficient_cells")
        self.assertEqual(candidate([d] * 16, -1)["reason"], "no_drop")
        self.assertEqual(jump([d, u], [u, u])["reason"], "no_separated_flanks")

    def test_isentropic_compression_has_no_entropy_jump(self):
        u = gas(1., 1., -2.)
        d = gas(2., 2. ** GAMMA, -0.5)
        self.assertEqual(jump([d, d], [u, u])["reason"], "no_separated_flanks")

    def test_independent_jump_conditions(self):
        d, u = shock()[8], shock()[-1]
        bad = d._replace(v=-0.5)
        result = jump([bad] * 2, [u] * 2)
        self.assertEqual(result["reason"], "incompatible_jump")
        self.assertTrue(result["density_ok"])
        self.assertFalse(result["velocity_ok"])
        bad = gas(2., 57 / 20, -2. + math.sqrt((57 / 20 - 3 / 5) / 2))
        result = jump([bad] * 2, [u] * 2)
        self.assertFalse(result["density_ok"])
        self.assertTrue(result["velocity_ok"])

    def test_fold_and_measured_reversal_are_separate(self):
        rows = [dict(a=a, dm_x_1=0.25, dm_x_3=0.25 + gap)
                for a, gap in ((0.25, 0.2), (0.4, 0.1), (0.45, 0.05), (0.55, -0.05))]
        pre, index, at = timing(rows, 4)
        self.assertEqual((pre, index), (1, 2))
        self.assertAlmostEqual(at, 0.5)
        self.assertEqual(timing(rows[:3], 4), (1, None, None))
        with self.assertRaises(ValueError):
            timing(rows[::-1], 4)

    def test_restriction_preserves_mass_and_signed_log_entropy(self):
        a = [gas(1., 1., 0.)] * 4
        b = [gas(m, m ** GAMMA * k, v) for m, k, v in
             ((1., 2., 3.), (3., 0.5, -1.), (1., 1., 0.), (1., 1., 0.))]
        stats = statistics(b, a)
        self.assertAlmostEqual(stats["positive"], math.log(2) / 6)
        self.assertAlmostEqual(stats["negative"], -math.log(2) / 2)
        self.assertAlmostEqual(stats["below_mass"], 0.5)
        pair = restriction(b, a, 2)
        self.assertEqual(pair[0][0], 2.)
        self.assertAlmostEqual(pair[0][1], -0.5 * math.log(2))
        self.assertAlmostEqual(sum(m * x for m, x in pair) / 3, stats["mean_log_k"])
        with self.assertRaises(ValueError):
            compare((0.3, a, a), (0.31, b, a))
        with self.assertRaises(ValueError):
            restriction(b, a, 3)

    def test_reject_inconsistent_pressure_or_entropy(self):
        r = dict(rho_0=1., pressure_0=-1., entropy_0=1., q_0=0., gas_mass=1.)
        with self.assertRaisesRegex(ValueError, "profile"):
            cells(r, 1)
        r.update(pressure_0=1., entropy_0=2.)
        with self.assertRaisesRegex(ValueError, "profile"):
            cells(r, 1)


if __name__ == "__main__":
    unittest.main()
