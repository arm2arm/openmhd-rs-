"""Analytic controls for spherical overlap reductions and shock candidates."""
import math
import unittest

import profiles as p


def uniform(n, rho=1., u=1., v=0., outer=2):
    return [(rho, v, (p.GAMMA-1)*rho*u)]*(outer*n)


def fronts(n=160, faces=(31, 38, 45), inner=(16/7, 0., 57/20), outer=(1., -9/8, 3/5)):
    return {t: [inner]*f+[outer]*(2*n-f) for t, f in zip((75, 80, 85), faces)}


class Profiles(unittest.TestCase):
    def test_normalizations(self):
        # The outer radius beyond the common domain has deliberately different gas.
        left = uniform(16, 3., 3., -2.) + [(10., 4., 7.)]*16
        right = uniform(50, 2., 2.)
        result = p.compare(left, 16, right, 50, .025)
        self.assertEqual(len(result["bins"]), 64)
        self.assertEqual(result["core_radius"], .125)
        self.assertIsNone(result["split_bin"])
        self.assertEqual(result["bins"][0]["right"]["count"], 2)
        self.assertTrue(result["bins"][0]["left"]["below_200"])
        for region in ("core", "resolved", "full", "exterior", "all"):
            part = result["regions"][region]
            self.assertAlmostEqual(part["rho"], .5)
            self.assertAlmostEqual(part["u"], .5)
            self.assertAlmostEqual(part["vr"], 2.)
            self.assertAlmostEqual(part["right_mass"], 8*math.pi*(part["hi"]**3-part["lo"]**3)/3)
        self.assertEqual(result["regions"]["resolved"]["bin_count"], 28)

    def test_exact_core_cut(self):
        left, right = uniform(64), uniform(64)
        left[4] = uniform(64, rho=2.)[0]
        result = p.compare(left, 64, right, 64, .025)
        split, regions = result["split_bin"], result["regions"]
        a, cut, b = 4/64, .075, 5/64
        self.assertEqual(split["core"]["hi"], cut)
        self.assertEqual(split["resolved"]["lo"], cut)
        self.assertEqual(split["core"]["left"]["count"], 1)
        self.assertEqual(split["resolved"]["left"]["count"], 2)
        self.assertAlmostEqual(regions["core"]["rho"], (cut**3-a**3)/cut**3)
        self.assertAlmostEqual(regions["resolved"]["rho"], (b**3-cut**3)/(1-cut**3))
        self.assertAlmostEqual(regions["full"]["rho"], b**3-a**3)
        self.assertAlmostEqual(regions["all"]["rho"], (b**3-a**3)/8)
        self.assertEqual(regions["exterior"]["rho"], 0.)
        # A decimal softening can also coincide with an exact native boundary.
        edge = p.compare(uniform(100), 100, uniform(100), 100, .1)["split_bin"]
        self.assertEqual(edge["resolved"]["left"]["count"], 2)

    def test_mass_weighted_shells(self):
        # First two shell volumes are in ratio 1:7, with equal masses.
        left, right = uniform(64), uniform(32)
        left[0] = uniform(64, 7., 2., -3.)[0]
        left[1] = uniform(64, 1., 4., 5.)[0]
        right[0] = uniform(32, 7/4, 3., 1.)[0]
        result = p.compare(left, 64, right, 32, .05)
        first = result["bins"][0]["left"]
        self.assertEqual(first["count"], 2)
        self.assertAlmostEqual(first["rho"], 7/4)
        self.assertAlmostEqual(first["vr"], 1.)
        self.assertAlmostEqual(first["u"], 3.)
        for k in ("rho", "u", "vr"):
            self.assertAlmostEqual(result["regions"]["full"][k], 0.)

    def test_mach_two(self):
        # True speed 7/8, upstream gas velocity -9/8 and sound speed 1.
        result = p.shock(fronts(), 160, .025)
        self.assertTrue(result["detected"])
        self.assertEqual(result["radius"], 38/160)
        self.assertAlmostEqual(result["speed"], 7/8)
        self.assertAlmostEqual(result["mach"], 2.)
        self.assertFalse(result["in_core"])
        self.assertEqual(result["frames"]["80"]["upstream"]["count"], 3)
        self.assertGreater(result["frames"]["80"]["downstream"]["mean_log_k"],
                           result["frames"]["80"]["upstream"]["mean_log_k"])
        core = p.shock(fronts(), 160, .1)
        self.assertTrue(core["in_core"])
        self.assertTrue(core["frames"]["80"]["flank_touches_core"])
        self.assertEqual(result["radius"], core["radius"])

    def test_reject_weak_or_stationary(self):
        for series, reason in (
                (fronts(faces=(31, 31, 45)), "not_outward"),
                (fronts(inner=(16/7, 9/8, 57/20), outer=(1., 0., 3/5)), "not_supersonic"),
                (fronts(inner=(10., 0., 2.)), "80_no_entropy_rise"),
                (fronts(inner=(16/7, -2., 57/20)), "80_no_compression")):
            result = p.shock(series, 160, .025)
            self.assertIn(reason, result["reasons"])
            self.assertFalse(result["detected"])
            self.assertIsNone(result["radius"])
            self.assertIsNotNone(result["candidate_radius"])

    def test_peak_support(self):
        flat = p.shock({t: uniform(32) for t in (75, 80, 85)}, 32, .05)
        self.assertIsNone(flat["radius"])
        self.assertIsNone(flat["mach"])
        self.assertIn("80_no_pressure_drop", flat["reasons"])
        # A stronger unsupported inner peak must not be replaced by the outer one.
        series = fronts(32, (8, 10, 12))
        for rows in series.values():
            rows[0] = (5., 1., 100.)
        report = p.shock(series, 32, .05)
        self.assertIsNone(report["radius"])
        self.assertEqual(report["frames"]["80"]["face"], 1)
        self.assertIn("80_insufficient_flanks", report["reasons"])

    def test_invalid_records(self):
        good = uniform(64)
        for row in ((0., 1., 1.), (1., 0., -1.), (1., math.nan, 1.), (math.inf, 0., 1.), (1.,)):
            bad = [row]+good[1:]
            with self.assertRaises(ValueError):
                p.compare(bad, 64, good, 64, .05)
            with self.assertRaises(ValueError):
                p.shock({75: good, 80: bad, 85: good}, 64, .05)
        for eps in (0., math.nan, .5):
            with self.assertRaises(ValueError):
                p.compare(good, 64, good, 64, eps)
        with self.assertRaises(ValueError):
            p.compare(good[:-1], 64, good, 64, .05)
        with self.assertRaises(ValueError):
            p.shock({75: good, 80: good}, 64, .05)
        with self.assertRaises(ValueError):
            p.shock({75: good, 80: good, 85: uniform(64, outer=3)}, 64, .05)


if __name__ == "__main__":
    unittest.main()
