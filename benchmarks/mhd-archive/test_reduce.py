"""REANA checks for the archive analysis, independent of the historical gates."""

import json
import math
import unittest

import numpy as np

import reduce


class Diagnostics(unittest.TestCase):
    def test_linear_interpolation_and_field_axes(self):
        z, x = np.indices((8, 8))
        r, samples = reduce.radial_samples(3 * x + 7 * z)
        np.testing.assert_allclose(samples[0], 35 + 24 * r)
        np.testing.assert_allclose(samples[90], 35 + 56 * r)
        profiles = np.repeat((2 - r)[None, :], 360, axis=0)
        profiles[[45, 225]] += 0.1
        report, _ = reduce.contour(r, profiles, 1.8)
        self.assertAlmostEqual(report["parallel"], 0.3)
        self.assertAlmostEqual(report["perpendicular"], 0.2)

    def test_gaps_and_multiple_fronts_exclude_angular_comparison(self):
        samples = np.tile([0, 2, 1, 0, 0], (360, 1))
        samples[0] = 0
        samples[1] = [0, 2, 0, 2, 0]
        report, radii = reduce.contour(np.arange(5), samples, 1)
        self.assertEqual(report, {"rays_with_unique_outer_crossing": 358})
        self.assertIsNone(radii)

    def test_uniform_translation_and_angular_momentum(self):
        # A fixed cube of side one cuts a single cell, rho=2, v=(1,-2,0).
        rows = np.zeros((1, 14))
        rows[0, :3] = [0.25, 0, 0]
        rows[0, 3:6] = 2
        rows[0, 6:9] = [8, 16, 2]
        rows[0, 11:] = [1, -2, 0]
        self.assertEqual(reduce.cube(rows, 0.5), (2, 6, 6))
        self.assertEqual(reduce.angular_momentum(rows), [0, 0, -8])
        with self.assertRaises(ValueError):
            reduce.cube(rows, 1)

    def test_guide_energy_bounds(self):
        # A relative uniform +0.25 field shift attains the upper bound.
        record = b"relative_field_rms 0.25\nrelative_mean_drift 0.25\n"
        low, high = reduce.guide_energy(record)["fractional_magnetic_energy_change_range"]
        self.assertEqual(low, 0.75**2 - 1)
        self.assertEqual(high, 1.25**2 - 1)

    def test_slab_budget_columns_and_incomplete_history(self):
        data = (b"REFINEMENT collapse 8 flow adaptive 1 3\n"
                b"BUDGET 0 0 0 0 0 0 0 0\nBUDGET 1 0 0 0 0 0.01 0.02 10\n"
                b"ERROR 1 0.735 0.125 1 1 0.25 0 0\nEND 1\n")
        result = reduce.slab(data)
        self.assertEqual(result["max_relative_mass_drift"], 0.02)
        self.assertEqual(result["max_momentum_component_drift_over_mass"], 0.01)
        self.assertEqual(result["normalized_flux_freezing_defect_range"], [0.125, 0.375])
        with self.assertRaises(ValueError):
            reduce.slab(data.replace(b"BUDGET 1", b"BUDGET 0"))

    def test_archive_replay(self):
        def compare(expected, actual):
            if isinstance(expected, dict):
                self.assertEqual(expected.keys(), actual.keys())
                for name in expected:
                    with self.subTest(field=name):
                        compare(expected[name], actual[name])
            elif isinstance(expected, list):
                self.assertEqual(len(expected), len(actual))
                for a, b in zip(expected, actual):
                    compare(a, b)
            elif isinstance(expected, int):
                self.assertEqual(expected, actual)
            else:
                self.assertTrue(math.isclose(expected, actual, rel_tol=1e-12, abs_tol=1e-14),
                                (expected, actual))

        expected = json.loads((reduce.HERE / "measurements.json").read_text())
        self.assertEqual(len(reduce.PINS), 16)
        compare(expected, reduce.reduce_archive())


if __name__ == "__main__":
    unittest.main()
