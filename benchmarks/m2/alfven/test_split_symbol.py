"""Independent identities for the uniform-grid curl diagnostic."""

from fractions import Fraction
import math
import unittest

from split_symbol import RADII, SIZES, curl, derivative, modes, norm, response, subtract, symbol


class SymbolTests(unittest.TestCase):
    def test_constant_nyquist_and_reflection(self):
        for n in SIZES:
            self.assertEqual(norm(symbol(n, RADII[0], (0, 0, 0))[0]), 0.)
            self.assertLess(norm(symbol(n, RADII[0], (0, n//2, 0))[0]), 2e-13)
            a, d = symbol(n, RADII[0])
            b, e = symbol(n, RADII[0], (-1, -2, -3))
            self.assertEqual(d, e)
            self.assertLess(norm(tuple(x+y for x, y in zip(a, b))), 2e-13)

    def test_isotropic_derivative_and_folding(self):
        for n in SIZES:
            d, diagonal = symbol(n, RADII[0], (1, 0, 0))
            self.assertGreater(d[0], 0.)
            self.assertLess(math.hypot(*d[1:]), 1.e-13)
            self.assertGreater(diagonal, 0.)
        # Opposite lifts of the x offset at 4 cancel on the eight-grid.
        self.assertLess(symbol(8, RADII[0])[1]/64, symbol(16, RADII[0])[1]/256)

    def test_singular_support_fails(self):
        with self.assertRaisesRegex(ValueError, "positive definite"):
            derivative(Fraction(1))

    def test_unscreened_orthogonality_and_positive_screen(self):
        for n in SIZES:
            d, _, target, a = modes(n, RADII[0])
            residual = subtract(target, curl(d, a["minimum_L2"]))
            self.assertLess(norm(curl(d, residual)), 1.e-13)
            values = response(n, RADII[0])["responses"]
            errors = [values[key]["rms_over_amplitude"] for key in ("original", "projected", "mesh_scaled", "minimum_L2")]
            self.assertTrue(all(y <= x+1.e-14 for x, y in zip(errors, errors[1:])))

    def test_complex_cross_product_sign(self):
        self.assertEqual(curl((0., 0., 2.), (1., 0., 0.)), (0., 2j, 0.))
        self.assertEqual(curl((0., 0., 2.), (0., 1j, 0.)), (2., 0., 0.))


if __name__ == "__main__":
    unittest.main()
