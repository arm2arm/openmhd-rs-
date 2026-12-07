"""Checks on the independent localized CF-SPACE volume reference."""
from itertools import product
from math import factorial, prod
import unittest

import numpy as np

from m2c_localized_volume import gradient, tetrahedral_means
from m2c_polynomial_reference import SUPPORT, potential, triangle_averages


class LocalizedVolumeTests(unittest.TestCase):
    def test_gradient_matches_centered_differences_in_the_published_cutoff(self):
        points = np.array([[.51, .53, .52], [.66, .64, .54], [.71, .58, .69],
                           [.81, .61, .57], [.02, .55, .50], [.97, .49, .43]])
        shifted = points - .5
        for powers in ((0, 0, 0), (1, 1, 0), (1, 1, 1), (3, 0, 0)):
            dx = 1e-6 * np.eye(3)
            positive = potential(points[:, None] + dx, powers)
            negative = potential(points[:, None] - dx, powers)
            np.testing.assert_allclose(gradient(shifted, powers), (positive-negative)/2e-6,
                                       rtol=2e-7, atol=2e-8)

    def test_all_plateau_tetrahedral_gradients_match_polynomial_moments(self):
        side = 0.125
        tet = np.vstack((np.zeros((1, 3)), np.eye(3)*side))[None] + .5
        for powers in product(range(4), repeat=3):
            degree = sum(powers)
            if degree > 3:
                continue
            exact = np.zeros(3)
            for axis, power in enumerate(powers):
                if power:
                    reduced = list(powers)
                    reduced[axis] -= 1
                    exact[axis] = (power / SUPPORT * (side / SUPPORT)**(degree - 1)
                                   * 6 * prod(factorial(k) for k in reduced) / factorial(degree + 2))
            mean, change, visits = tetrahedral_means(tet, powers)
            np.testing.assert_allclose(mean[0], exact, rtol=0, atol=3e-15)
            self.assertEqual(change[0], 0.)
            self.assertEqual(visits[0], 1)

    def test_transition_volume_matches_independent_surface_integrals(self):
        tet = np.array([[.55, .61, .53], [.85, .62, .60], [.60, .82, .60], [.63, .66, .77]])
        volume = abs(np.linalg.det(tet[1:] - tet[0])) / 6
        center = tet.mean(axis=0)
        faces = np.array([np.delete(tet, i, axis=0) for i in range(4)])
        area_vector = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])/2
        sign = np.sign(np.einsum("fk,fk->f", area_vector, faces.mean(axis=1) - center))
        for powers in ((1, 1, 0), (1, 1, 1)):
            face, error, _ = triangle_averages(faces, powers)
            exact = np.einsum("fk,f,f->k", area_vector, sign, face) / volume
            exact_bound = np.einsum("fk,f->k", abs(area_vector), error) / volume
            volume_average, change, visits = tetrahedral_means(tet[None], powers)
            self.assertLess(float(np.max(abs(exact - volume_average[0]) + exact_bound))*SUPPORT, 1e-5)
            self.assertLess(change[0]*SUPPORT, 2.01e-7)
            self.assertGreater(visits[0], 1)
            translated, _, _ = tetrahedral_means(tet[None] + [1, -1, 1], powers)
            np.testing.assert_allclose(translated, volume_average, rtol=0, atol=2e-10)


if __name__ == "__main__":
    unittest.main()
