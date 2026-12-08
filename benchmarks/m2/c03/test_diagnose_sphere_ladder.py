"""Small checks of the sphere-ladder diagnosis helpers (no campaign data)."""

import unittest

import numpy as np

from diagnose_sphere_ladder import RELATIVE, fourier, l1, limiter, shift


class DiagnosisHelpers(unittest.TestCase):
    def test_frozen_shifts_are_whole_cells_on_the_ladder(self):
        for n in (8, 16, 32):
            for relative in RELATIVE.values():
                cells = relative * n
                self.assertTrue(np.all(cells == np.rint(cells)))

    def test_shift_is_an_exact_periodic_translation(self):
        n = 8
        field = np.random.default_rng(3).normal(size=(n, n, n, 3))
        moved = shift(field, (1, 2, -3))
        # Value at (x, y, z) moves to (x + 1, y + 2, z - 3); arrays are (z, y, x).
        self.assertTrue(np.array_equal(moved[(4 - 3) % n, (5 + 2) % n, (6 + 1) % n], field[4, 5, 6]))
        self.assertTrue(np.array_equal(shift(moved, (-1, -2, 3)), field))
        self.assertEqual(l1(moved), l1(field))

    def test_fourier_split_separates_amplitude_from_phase(self):
        n = 8
        field = np.random.default_rng(5).normal(size=(n, n, n, 3))
        scaled = fourier(0.5 * field, field)
        self.assertAlmostEqual(scaled["amplitude_share"], 1.0, places=12)
        self.assertAlmostEqual(scaled["energy_ratio"], 0.25, places=12)
        moved = fourier(shift(field, (1, 0, 0)), field)
        self.assertAlmostEqual(moved["amplitude_share"], 0.0, places=12)
        self.assertAlmostEqual(moved["energy_ratio"], 1.0, places=12)

    def test_limiter_keeps_smooth_extrema_and_clips_a_spike(self):
        n = 16
        x = (np.arange(n) + .5) / n
        z, y, xx = np.meshgrid(x, x, x, indexing="ij")
        smooth = np.stack([np.sin(2 * np.pi * xx), np.cos(2 * np.pi * y), np.sin(2 * np.pi * z)], axis=-1)
        scale, clipped, _ = limiter(smooth, n)
        self.assertTrue(np.all(scale == 1.0))
        self.assertEqual(clipped.max(), 0.0)
        spike = np.zeros((n, n, n, 3))
        spike[5, 6, 7] = 1.0
        scale, clipped, _ = limiter(spike, n)
        self.assertLess(scale.min(), 1.0)
        self.assertGreater(clipped.max(), 0.0)


if __name__ == "__main__":
    unittest.main()
