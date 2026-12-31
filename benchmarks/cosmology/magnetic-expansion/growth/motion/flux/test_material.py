"""Independent material-coordinate controls."""
from math import cos, nan, pi, sin
from unittest import TestCase, main

import material as m


class Flux(TestCase):
    def test_inverse(self):
        for k in range(1025):
            q = k/1024
            self.assertLessEqual(abs(m.label(q+.0005*sin(2*pi*q)/pi)-q), 3.e-16)
        for edge in (0., 1.):
            self.assertEqual(m.label(edge), edge)

    def test_initial(self):
        for n in (8, 16):
            h = 1/n
            amp = .001*sin(pi*h)/(pi*h)
            mass = [h*(1+amp*cos(2*pi*(i+.5)*h)) for i in range(n)]
            data = m.compare([h]*n, mass, [h]*n)
            self.assertLess(data["peak"], 1.e-14)
            self.assertIsNone(data["relative_rms"])

    def test_compression(self):
        # The particles initially at quarter points now enclose unequal lengths.
        p = .0005/pi
        mass = [.25+p, .25-p, .25-p, .25+p]
        data = m.compare([.125, .375, .375, .125], mass, [.25]*4)
        for observed, expected in zip(data["predicted"], [2., 2/3, 2/3, 2.], strict=True):
            self.assertAlmostEqual(observed, expected, places=14)
        self.assertLess(data["relative_rms"], 1.e-14)
        self.assertLess(data["cumulative_peak"], 1.e-15)

    def test_balanced_loss(self):
        # A global flux check alone would miss this exchange.
        data = m.compare([.25, .75], [1., 1.], [.375, .625])
        self.assertEqual(data["imbalance"], 0.)
        self.assertAlmostEqual(data["peak"], .5)
        self.assertAlmostEqual(data["cumulative_peak"], .125)
        self.assertAlmostEqual(data["rms"], (1/12)**.5)
        self.assertAlmostEqual(data["relative_rms"], .5)

    def test_invalid(self):
        for s in (-.001, 1.001, nan):
            with self.assertRaises(ValueError):
                m.label(s)
        good = [.5, .5]
        for rows in ((good, [1., 0.], good), ([.3, .3], good, good), (good, good, [nan, .5]),
                     (good, good, [.5]), ([1., 0.], good, good), ([], [], [])):
            with self.assertRaises(ValueError):
                m.compare(*rows)


if __name__ == "__main__":
    main()
