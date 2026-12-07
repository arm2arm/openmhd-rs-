"""Analytic controls for the C03 Cartesian reference measurements."""

import unittest

import numpy as np

from review_athena_refinement import CHANNELS, adjacent_difference, restrict, spectrum


class ReferenceRefinementTests(unittest.TestCase):
    def test_restriction_preserves_each_block_and_global_conserved_means(self):
        fine = np.empty((4, 4, 4, len(CHANNELS)), dtype=np.float64)
        exact = np.empty((2, 2, 2, len(CHANNELS)), dtype=np.float64)
        for i, j, k in np.ndindex(4, 4, 4):
            block = i // 2, j // 2, k // 2
            value = 2 * block[0] + 5 * block[1] + 13 * block[2] + np.arange(len(CHANNELS))
            exact[block] = value
            # All eight child perturbations have zero mean in each channel.
            fine[i, j, k] = value + (2 * (i % 2) - 1) * (1 + j % 2 + 3 * (k % 2))
        restricted = restrict(fine, 2)
        np.testing.assert_array_equal(restricted, exact)
        np.testing.assert_array_equal(restricted.mean(axis=(0, 1, 2)), fine.mean(axis=(0, 1, 2)))
        matched = adjacent_difference(exact, fine)
        self.assertEqual(list(matched["component_l1"].values()), [0.0] * len(CHANNELS))
        fine[0, 0, 0, 0] += 4.0
        changed = adjacent_difference(exact, fine)
        self.assertEqual(changed["component_l1"]["dens"], 4.0 / 4**3)

    def test_magnetic_spectrum_resolves_mean_and_two_named_wavenumbers(self):
        n = 8
        phase = np.arange(n) * (2 * np.pi / n)
        field = np.zeros((n, n, n, 3), dtype=np.float64)
        field[..., 0] = 3.0
        field[..., 1] = 2 * np.cos(phase)[:, None, None]
        field[..., 2] = 4 * np.sin(2 * phase)[None, :, None]

        result = spectrum(field)
        expected = np.zeros(len(result["magnetic_energy_by_shell"]))
        expected[:3] = 4.5, 1.0, 4.0
        np.testing.assert_allclose(result["magnetic_energy_by_shell"], expected, rtol=0.0, atol=2e-14)
        self.assertAlmostEqual(result["magnetic_energy_spectrum"], 9.5, places=14)
        self.assertAlmostEqual(result["magnetic_energy_real_space"], 9.5, places=14)


if __name__ == "__main__":
    unittest.main()
