"""Independent controls for the CF-SPACE localized potential oracle."""

from itertools import product
import math
import unittest

import numpy as np
from scipy.integrate import dblquad

from m2c_polynomial_reference import potential, triangle_averages


class LocalizedPolynomialReferenceTests(unittest.TestCase):
    def test_all_plateau_monomials_through_degree_three(self):
        points = np.array([[[0.5, 0.5, 0.5], [0.625, 0.5, 0.5], [0.5, 0.625, 0.5]]])
        for powers in product(range(4), repeat=3):
            a, b, c = powers
            if a + b + c > 3:
                continue
            observed, error, visits = triangle_averages(points, powers)
            expected = 0 if c else (
                2 * math.factorial(a) * math.factorial(b) / math.factorial(a + b + 2)
                * (5 / 14)**(a + b)
            )
            self.assertLessEqual(abs(observed[0] - expected), error[0])
            self.assertLess(error[0], 2e-12)
            self.assertEqual(visits[0], 1)

    def test_transition_against_independent_adaptive_integrals(self):
        triangle = np.array([[0.595, 0.56, 0.55], [0.834, 0.66, 0.525], [0.62, 0.728, 0.77]])

        def scalar(v, u, powers):
            x = triangle[0] + u*(triangle[1] - triangle[0]) + v*(triangle[2] - triangle[0]) - 0.5
            s = (math.fsum(t*t for t in x) - 0.04) / 0.0825
            if s >= 1:
                return 0
            bump = 1.0
            if 0 < s < 1:
                a = math.exp(-1 / (1 - s))
                b = math.exp(-1 / s)
                bump = a / (a + b)
            return 2 * bump * math.prod((t / 0.35)**p for t, p in zip(x, powers))

        for powers in [(0, 0, 0), (1, 1, 0), (1, 1, 1), (0, 0, 3)]:
            observed, bound, visits = triangle_averages(triangle[None, :], powers)
            exact, adaptive_error = dblquad(
                scalar, 0, 1, lambda u: 0, lambda u: 1 - u,
                args=(powers,), epsabs=8e-13, epsrel=8e-13,
            )
            self.assertLessEqual(abs(observed[0] - exact), bound[0] + adaptive_error)
            self.assertLess(bound[0], 1e-10)
            self.assertGreater(visits[0], 1)

    def test_periodic_translation_orientation_and_outside(self):
        triangle = np.array([[0.62, 0.69, 0.55], [0.76, 0.62, 0.54], [0.63, 0.52, 0.77]])
        zero = np.array([[0.97, 0.22, 0.26], [1.01, 0.26, 0.25], [1.03, 0.28, 0.26]])
        batch = np.stack([triangle, triangle[::-1] + [1, -1, 2], zero])
        observed, bound, visits = triangle_averages(batch, (1, 2, 0))
        self.assertAlmostEqual(observed[0], observed[1], places=13)
        self.assertGreater(observed[0], 0)
        self.assertEqual(observed[2], 0)
        self.assertEqual(visits[2], 1)
        self.assertLess(max(bound), 1e-10)
        values = potential(batch, (1, 2, 0))
        np.testing.assert_allclose(values[0], values[1, ::-1], atol=1e-14)
        np.testing.assert_array_equal(values[2], 0)

    def test_rejects_an_unsupported_chart_and_monomial(self):
        triangle = np.array([[[0., 0.5, 0.5], [1.4, 0.5, 0.5], [0.5, 0.6, 0.5]]])
        with self.assertRaisesRegex(ValueError, "support chart"):
            triangle_averages(triangle, (2, 1, 0))
        with self.assertRaisesRegex(ValueError, "degree at most three"):
            triangle_averages(triangle, (2, 1, 1))


if __name__ == "__main__":
    unittest.main()
