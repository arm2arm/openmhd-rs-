"""Independent cubic stencil, phase, limit and contamination controls."""
import unittest

import numpy as np

from induction import MEAN, compatible, divergences, geometry, SITES
from magnetic_spectrum import faces, symbols, spectrum


class Symbols(unittest.TestCase):
    def test_face_quadrature(self):
        points, weights = faces()
        self.assertEqual(len(points), 24)
        self.assertFalse(np.any(np.all(points == 0, axis=1)))
        np.testing.assert_allclose(weights.sum(axis=-1), 1., atol=1e-14)
        np.testing.assert_allclose(weights[:, 0]@points, .5*np.eye(3), atol=1e-14)
        np.testing.assert_allclose(weights[:, 1]@points, -.5*np.eye(3), atol=1e-14)
        for i in range(3):
            moment = weights[i, 0]@(points**2)
            expected = np.full(3, 1/12)
            expected[i] = 1/4
            np.testing.assert_allclose(moment, expected, atol=1e-14)

    def test_physical_face_sums_and_unequal_modes(self):
        width, center = geometry(SITES)
        x, y, z = SITES.T
        a = np.stack((.01*np.sin(2*np.pi*z), .03*np.cos(2*np.pi*(x-y)),
                      np.sin(2*np.pi*(x+2*y))), axis=1).reshape(8, 8, 8, 3)
        samples, weights = faces()
        shifted = np.stack([np.roll(a, -delta[::-1], axis=(0, 1, 2))
                            for delta in samples])
        b = np.zeros_like(a)+MEAN
        for axis, (p, m) in enumerate(weights):
            plus, minus = np.tensordot([p, m], shifted, axes=1)
            face = .5*(plus+np.roll(minus, -1, axis=2-axis))
            b += np.cross(np.eye(3)[axis], 8*(face-np.roll(face, 1, axis=2-axis)))
        div = divergences(b, width, center)
        row = spectrum(a, b, div)
        self.assertGreater(row["low"], 1e-4)
        self.assertLess(np.linalg.norm(row["shells"][3:]), 1e-12)
        coupled = divergences(MEAN+compatible(a, width), width, center)
        self.assertLess(np.abs(coupled[..., :2]).max(), 1e-12)
        self.assertGreater(np.abs(coupled[..., 2]).max(), 1e-4)
        with self.assertRaisesRegex(ValueError, "Stokes symbol"):
            spectrum(a, b+.01, div)
        div[0, 0, 0, 1] += .01
        with self.assertRaisesRegex(ValueError, "cell and mean symbols"):
            spectrum(a, b, div)

    def test_uniform_and_highest_modes(self):
        for side in (8, 16, 32):
            stokes, centered, shells = symbols(side)
            self.assertEqual(shells.max(), side//2)
            self.assertEqual(shells[0, 0, 0], 0)
            for operator in (stokes, centered):
                np.testing.assert_allclose(operator[::side//2, ::side//2, ::side//2],
                                           0., atol=1e-12)


if __name__ == "__main__":
    unittest.main()
