"""Static checks of the shared exchange used for the paired comparison."""

import unittest

import numpy as np

from m2b_periodic_geometry import cartesian, generators
from run_case import BACKGROUND, magnetic


class ExchangeTests(unittest.TestCase):
    def setUp(self):
        self.n = 4
        self.mesh = cartesian(self.n, generators(self.n, False))
        self.trace = np.zeros_like(self.mesh["normal"])
        self.trace[:, 2] = np.sin(2*np.pi*self.mesh["face"][:, 0])

    def test_signed_periodic_stokes_average(self):
        field, paired = magnetic(self.mesh, self.trace)
        x = self.mesh["cell"][:, 0]
        expected = np.tile(BACKGROUND, (len(x), 1))
        expected[:, 1] -= 2*self.n*np.sin(np.pi/self.n)*np.cos(2*np.pi*x)
        np.testing.assert_allclose(field, expected, rtol=0, atol=1e-12)
        self.assertLessEqual(paired, 1e-12)

    def test_constant_shift_and_orientation(self):
        m = self.mesh
        reverse = dict(m, left=m["right"], right=m["left"], normal=-m["normal"])
        before, _ = magnetic(m, self.trace)
        after, _ = magnetic(reverse, self.trace + np.array([3., 1., -2.]))
        np.testing.assert_allclose(after, before, rtol=0, atol=1e-12)
        np.testing.assert_allclose(np.average(after, axis=0, weights=m["vol"]), BACKGROUND,
                                   rtol=0, atol=1e-12)

    def test_invalid_exchange_rejected(self):
        self.trace[1, 0] = np.nan
        with self.assertRaises(ValueError):
            magnetic(self.mesh, self.trace)


if __name__ == "__main__":
    unittest.main()
