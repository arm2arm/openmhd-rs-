"""Small analytic controls for the fixed-field gas work comparison."""
import math
import unittest

import assignment as cic
import shape as s


class Shape(unittest.TestCase):
    def test_spectral_sign(self):
        n = 7
        green = cic.Green(n)
        wave = [math.tau*i/n for i in range(n) for _ in range(n*n)]
        mass = [(1+.3*math.cos(x))/n**3 for x in wave]
        force = s.spectral_x(green, mass)
        gain = -.6*math.exp(-(3*math.pi/n)**2)/(math.sin(math.pi/n)/(math.pi/n))**4
        for x, g in zip(wave, force):
            self.assertAlmostEqual(g, gain*math.sin(x), delta=2e-15)
        self.assertAlmostEqual(math.fsum(m*g for m, g in zip(mass, force)), 0., delta=1e-15)

    def test_wave_indices(self):
        # A constant multiplier keeps the highest modes measurable.
        for n in (4, 5):
            green = cic.Green(n)
            green.kernel = [-1/math.tau] * n**3
            k = n//2
            coord = [(math.tau*i/n, math.tau*j/n) for i in range(n) for j in range(n) for _ in range(n)]
            for kx, ky in ((k, 0), (1, k)):
                mode = [kx*x+ky*y for x, y in coord]
                mass = [math.cos(z)/n**3 for z in mode]
                force = s.spectral_x(green, mass)
                for z, g in zip(mode, force):
                    expected = 0. if 2*kx == n else -kx*math.sin(z)
                    self.assertAlmostEqual(g, expected, delta=5e-15)

    def test_knot_crossings(self):
        phi = [2., -1., 3., .5, 1.]
        force = [.125]*5
        for width in (.125, .35, 1.):
            for x, dx in ((.93, .41), (.05, -.42), (.3, 0.)):
                d, f = s.integrate(x, dx, width, phi, force)
                direct = [s.gather(cic.hats(u, width, 5), phi) for u in (x, x+dx)]
                self.assertAlmostEqual(d, direct[0]-direct[1], delta=1e-14)
                self.assertAlmostEqual(f, .125*dx, delta=1e-15)
                inverse = s.integrate(x+dx, -dx, width, phi, force)
                self.assertAlmostEqual(d, -inverse[0], delta=1e-14)
        for dx, w in ((.5, .2), (0., 0.), (.1, 1.1)):
            with self.assertRaises(ValueError):
                s.integrate(.2, dx, w, phi, force)

    def test_path_order(self):
        phi = [2., -1., 3., .5, 1.]
        force = [1., -2., 4., 1., 3.]
        symmetric, _ = s.split(.95, .05, .125, .25, phi, force)
        self.assertAlmostEqual(symmetric["interaction"], 0., delta=1e-14)
        old, new = (.95, .125), (.075, .25)
        a, b = old
        c, d = new
        forward, error = s.split(a, c, b, d, phi, force)
        reverse, _ = s.split(c, a, d, b, phi, force)
        self.assertLess(error, 1e-14)
        # Near zero the interpolant is 2 + 5x - 20 max(x, 0).
        self.assertAlmostEqual(forward["translate_first"], .8625, delta=1e-14)
        self.assertAlmostEqual(forward["translate_last"], .75, delta=1e-14)
        self.assertAlmostEqual(forward["interaction"], -.1125, delta=1e-14)
        for key in ("translation", "shape", "spectral", "spatial"):
            self.assertAlmostEqual(forward[key], -reverse[key], delta=1e-14)
        self.assertAlmostEqual(forward["translate_first"], -reverse["translate_last"], delta=1e-14)
        direct = [s.gather(cic.hats(x, w, 5), phi) for x, w in (old, new)]
        self.assertAlmostEqual(forward["translation"]+forward["shape"], direct[0]-direct[1])
        self.assertEqual(s.split(a, c, b, b, phi, force)[0]["shape"], 0.)
        self.assertEqual(s.split(a, a, b, d, phi, force)[0]["translation"], 0.)

    def test_transverse_contraction(self):
        n = 5
        phi = [math.cos(i+1) for i in range(n**3)]
        yz = [cic.hats(.94, 1/3, n), cic.hats(.26, .4, n)]
        row = s.line(phi, n, *yz)
        for x in (.12, .48, .998):
            w = cic.hats(x, .27, n)
            self.assertAlmostEqual(s.gather(w, row), s.gather(cic.stencil([w, *yz], n), phi), delta=1e-15)


if __name__ == "__main__":
    unittest.main()
