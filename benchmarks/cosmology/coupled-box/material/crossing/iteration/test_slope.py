"""Analytic and centered-difference controls for the material pressure slopes."""
import math
import unittest

from slope import parts


class Slope(unittest.TestCase):
    def test_equal_width(self):
        # The limiting secant slope is half the instantaneous adiabatic slope.
        self.assertEqual(parts(.25, .125, 9/16, .25, .25), (5., 0.))

    def test_expansion(self):
        # h1/h0=8 gives r=1/4. The dissipative derivative vanishes.
        reversible, dissipative = parts(.25, .125, 1., .125, 1.)
        self.assertAlmostEqual(reversible, 116/147, delta=1e-15)
        self.assertEqual(dissipative, 0.)

    def test_centered_derivative(self):
        mass, dt, energy, h0 = .375, .25, .875, 1.25

        def pressures(h):
            r = (h/h0)**(-2/3)
            q = 2*mass*max(0., (h0-h)/dt)**2/(h0+h)
            return energy*(1-r)/(h-h0), 2*r*q/(1+r)

        for h1 in (.3125, .625, 1., 1.5, 2.5):
            step = 1e-5*h1
            left, right = pressures(h1-step), pressures(h1+step)
            slopes = parts(mass, dt, energy, h0, h1)
            for a, b, slope in zip(left, right, slopes):
                with self.subTest(width=h1, slope=slope):
                    self.assertTrue(math.isclose(slope, (a-b)/(2*step), rel_tol=2e-8, abs_tol=1e-13))

    def test_near_equal(self):
        # The secant's first correction is −80 x/81, x = h1/h0−1.
        # Keep the actual width difference even when the cube root rounds to one.
        for h1 in (1-2**-30, math.nextafter(1., 0.), math.nextafter(1., 2.), 1+2**-30):
            rev, diss = parts(.5, .25, 1., 1., h1)
            self.assertAlmostEqual(rev, 5/9-80*(h1-1)/81, delta=2e-15)
            if h1 < 1:
                self.assertAlmostEqual(diss/(16*(1-h1)), 1., delta=5e-9)
            else:
                self.assertEqual(diss, 0.)

    def test_domain(self):
        for i in range(5):
            for bad in (0., -1., math.inf, -math.inf, math.nan, True, None):
                args = [.125, .25, .3125, 1., .5]
                args[i] = bad
                with self.subTest(index=i, value=bad), self.assertRaises(ValueError):
                    parts(*args)
        with self.assertRaises(ValueError):
            parts(1., 1e-300, 1., 1., .5)
        with self.assertRaises(ValueError):
            parts(1., 1., 1., 1., 1e-300)


if __name__ == "__main__":
    unittest.main()
