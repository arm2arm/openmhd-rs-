"""Synthetic controls for the post-run damping and spectral calculations."""

import unittest

import numpy as np

from review import minimum, quadratic, regions


class ReviewTest(unittest.TestCase):
    def test_quadratic_of_common_fraction(self):
        v = np.array([0.75, 0.25])
        # Fine MS = 3(1-t)^2 + 1 and coarse MS = 1/4 at every t.
        fine = quadratic(np.array([2., 2.]), np.array([0., 2.]), v)
        coarse = quadratic(np.array([0., 1.]), np.array([0., 1.]), v)
        np.testing.assert_array_equal(fine - coarse, [3.75, -6., 3.])
        self.assertAlmostEqual(minimum(fine - coarse), 0.75)
        with self.assertRaises(ValueError):
            minimum(coarse - fine)

    def test_nyquist_boundary_and_radial_partition(self):
        n = 16
        index = np.indices((n, n, n)).reshape(3, -1).T
        volume = np.full(n**3, 1 / n**3)
        centroids = (index + 0.5) / n
        for mode, expected in ((4, 0.), (5, 0.5)):
            q = np.cos(2*np.pi*mode*index[:, 1]/n)
            power = regions(q, volume, centroids, n)
            self.assertAlmostEqual(power["total"], 0.5, delta=1e-12)
            self.assertAlmostEqual(power["beyond_coarse_nyquist"], expected, delta=1e-12)
            self.assertGreater(power["transition"], 0)
            self.assertLess(power["transition"], power["total"])


if __name__ == "__main__":
    unittest.main()
