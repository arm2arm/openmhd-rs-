"""Controls for the two reference integrals and signed RMS attribution."""

import unittest
import numpy as np

from accuracy import rate, score, split_error
from integrals import SUPPORT, circulation, surface_mean


class Integrals(unittest.TestCase):
    def test_triangle_and_reverse(self):
        # A_z=xy/R^2 on the plateau. The oriented normal is +x.
        triangle = np.array([[.55, .50, .50], [.55, .60, .50], [.55, .50, .60]])
        edges = np.stack((triangle, np.roll(triangle, -1, axis=0)), axis=1)
        powers = (1, 1, 0)
        expected = .05 * .005 / SUPPORT**2
        q, err = circulation(edges, powers)
        self.assertAlmostEqual(q.sum(), expected)
        self.assertLess(err.sum(), 1.e-10)
        reverse, _ = circulation(edges[:, ::-1], powers)
        np.testing.assert_allclose(q, -reverse, atol=1e-14)
        field, _ = surface_mean(triangle[None], powers, np.array([[1., 0., 0.]]))
        self.assertAlmostEqual(.005 * field[0], expected)

    def test_cubic_and_image(self):
        # x=y=z=t on the diagonal, so the integral is t^4/(4 R^3).
        segment = np.array([[[.5]*3, [.5625]*3]])
        for offset in (np.zeros(3), np.array([1., -1., 2.])):
            exact, _ = circulation(segment + offset, (1, 1, 1))
            self.assertAlmostEqual(exact[0], .0625**4 / (4 * SUPPORT**3))
        q, _ = circulation(np.array([[[.96, .5, .5], [1.04, .5, .54]]]), (0, 0, 0))
        self.assertEqual(q[0], 0.)

    def test_transition(self):
        tri = np.array([[.72, .51, .49], [.72, .69, .49], [.72, .55, .62]])
        powers = (1, 1, 1)
        line, _ = circulation(np.stack((tri, np.roll(tri, -1, axis=0)), axis=1), powers)
        field, _ = surface_mean(tri[None], powers, np.array([[1., 0., 0.]]))
        self.assertGreater(abs(line.sum()), 1e-5)
        self.assertAlmostEqual(.5 * .18 * .13 * field[0], line.sum(), delta=1.e-8)

    def test_invalid_chart(self):
        with self.assertRaises(ValueError):
            circulation(np.array([[[.25]*3, [.75]*3]]), (1, 1, 1))
        with self.assertRaises(ValueError):
            circulation(np.array([[[.51]*3, [.56]*3]]), (1, 1, 2))

    def test_cancellation(self):
        mesh = dict(vol=np.array([.5, .5]), left=np.array([0]), right=np.array([1]))
        exact, cubic = np.array([1.]), np.array([.25])
        actual = rate(mesh, cubic)
        result = split_error(mesh, cubic, exact, np.zeros(1), actual)
        self.assertEqual(result["cosine"], -1.)
        self.assertEqual(result["total_rms"], .5)
        with self.assertRaises(ValueError):
            split_error(mesh, cubic, exact, np.zeros(1), -actual)

    def test_uncertainty(self):
        area, ref = np.array([.2, .5]), np.array([.4, -.1])
        result = score(area, np.zeros(2), ref, np.full(2, 1e-8))
        self.assertEqual(result["relative"], 1.)
        self.assertLess(result["lower"], 1.)
        self.assertGreater(result["upper"], 1.)


if __name__ == "__main__":
    unittest.main()
