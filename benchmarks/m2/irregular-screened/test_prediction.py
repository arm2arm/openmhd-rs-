"""Centre exclusion, image equivalence and decision controls."""

import unittest
import numpy as np

from predict import weights, withheld
from score_prediction import sensitivity


class HeldOut(unittest.TestCase):
    def test_exact_cubic_and_missing_rank(self):
        points = np.random.default_rng(20261221).uniform(-1., 1., (48, 3))
        x, y, z = points.T
        row, _, _ = weights(points)
        self.assertAlmostEqual(row @ (2.1+x-y*z+5*x*y*z-2*z**3), 2.1, places=12)
        with self.assertRaises(ValueError):
            weights(points*[1, 1, 0])
        with self.assertRaises(ValueError):
            weights(np.vstack((points, np.zeros(3))))

    def test_periodic_exclusion(self):
        n = 6
        points = (np.indices((n, n, n)).reshape(3, -1).T+.5)/n
        volume = np.full(n**3, n**-3)
        field = np.zeros_like(points)
        field[:, 2] = .25
        field[0, 2] = 4.
        result, _ = withheld(points, volume, field)
        self.assertEqual(result[0, 2], .25)
        self.assertAlmostEqual(result[1, 2], result[n-1, 2], places=12)
        self.assertNotEqual(result[n-1, 2], .25)
        shifted = points + np.rint(3*points)
        alternate, _ = withheld(shifted, volume, field)
        np.testing.assert_allclose(alternate, result, atol=1.e-12, rtol=0.)

    def test_direction(self):
        error = np.array([[1., 0., 0.], [0., 0., 0.]])
        delta = np.array([[1., 0., 0.], [0., -2., 0.]])
        v = np.array([.75, .25])
        self.assertAlmostEqual(sensitivity(v, error, delta), 1.25)
        self.assertAlmostEqual(sensitivity(v, error, -delta), -.25)


if __name__ == "__main__":
    unittest.main()
