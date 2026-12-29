"""Synthetic controls for projected profiles, without archive or NumPy."""

import math
import unittest

import profiles as p


class Profiles(unittest.TestCase):
    def test_gaussian_width(self):
        for count in (30, 60):
            sigma = 0.47
            z = [(i + 0.5 - count/2) * 6/count for i in range(count)]
            fit = p.gas([2.7*math.exp(-0.5*(h/sigma)**2) for h in z])
            self.assertEqual(fit["fit_samples"], count//3)
            self.assertAlmostEqual(fit["Hg"], sigma, places=13)
            self.assertAlmostEqual(fit["log_intercept"], math.log(2.7), places=13)
            self.assertLess(fit["log_residual_rms"], 1e-14)

    def test_crossings_and_brackets(self):
        # The negative side dips through the threshold, rises, then dips again.
        result = p.dust([0.2, 0.8, 0.4, 1.2, 0.8, 0.4, 0.1, 0.05])
        self.assertEqual(result["center"], 1.)
        self.assertEqual(result["minus"]["count"], 2)
        self.assertEqual(result["plus"]["count"], 1)
        self.assertEqual(result["minus"]["bracket"], [0.375, 1.125])
        level = math.exp(-0.5)
        minus = 0.375 + (1.2-level)*0.75/0.8
        plus = 0.375 + (0.8-level)*0.75/0.4
        self.assertAlmostEqual(result["minus"]["distance"], minus)
        self.assertAlmostEqual(result["plus"]["distance"], plus)
        self.assertAlmostEqual(result["Hd"], (minus+plus)/2)
        self.assertAlmostEqual(result["plus_minus"], plus-minus)
        self.assertEqual(p.crossing(1., [0.1, 0.], 0.1)["bracket"], [0., 0.05])

    def test_missing_support(self):
        one_side = p.dust([0.1]*29 + [1.]*31)
        self.assertIsNotNone(one_side["minus"]["distance"])
        self.assertIsNone(one_side["plus"]["distance"])
        self.assertIsNone(one_side["Hd"])
        hollow = [1.]*29 + [0., 0.] + [1.]*29
        self.assertIsNone(p.dust(hollow)["Hd"])
        self.assertIsNone(p.gas(hollow)["Hg"])
        self.assertIsNone(p.gas([1.]*60)["Hg"])
        self.assertIsNone(p.gas([1 + (i-29.5)**2 for i in range(60)])["Hg"])

    def test_conservative_coarsening(self):
        values = [float(i+1) for i in range(60)]
        self.assertEqual(p.coarsen(values), [1.5 + 2*i for i in range(30)])
        stats = p.two_scales(values, p.dust, "Hd")
        self.assertAlmostEqual(stats["native"]["column"], 183.)
        self.assertEqual(stats["native"]["column"], stats["coarse"]["column"])
        self.assertIsNone(stats["height_coarse_minus_native"])

    def test_projection_and_mass(self):
        grid = [[1.]*100 + [3.]*100 for _ in range(60)]
        self.assertEqual(p.horizontal(grid), [2.]*60)
        rms = math.sqrt(3. - 0.1**2/12)
        rows = [dict(time=i/10, dust=12., mass=12., dust_height=rms-0.01) for i in range(2001)]
        layer = dict(start=100, end=200, pictures=51, cell=0.2, gas_height=rms,
                     dust_height=0.1, ratio=0.1/rms, stokes=1.)
        result = p.summarize(grid, [80.]*60, rows, layer)
        self.assertAlmostEqual(result["dust_endpoint"]["rms_minus_centroid"], 0.01)
        self.assertAlmostEqual(result["gas_time_mean"]["rms_relative_error"], 0.)
        self.assertFalse(result["original_rms_window"]["resolved"])
        self.assertIsNone(result["simultaneous_Hd_over_Hg"])
        rows[-1]["dust"] = 11.
        with self.assertRaises(ValueError):
            p.summarize(grid, [80.]*60, rows, layer)

    def test_damaged_input(self):
        with self.assertRaises(ValueError):
            p.verify(b"changed input", "0"*64, "fixture")
        with self.assertRaises(ValueError):
            p.horizontal([[1.]*200 for _ in range(59)])
        grid = [[1.]*200 for _ in range(60)]
        for invalid in (-1., math.nan, math.inf):
            grid[30][0] = invalid
            with self.assertRaises(ValueError):
                p.horizontal(grid)
        for data in ([0.]*60, [1.]*61, [1., -1.]):
            with self.assertRaises(ValueError):
                p.dust(data)


if __name__ == "__main__":
    unittest.main()
