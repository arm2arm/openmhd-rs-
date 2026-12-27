"""Analytic controls for the same-state long-force decomposition."""
import math
import unittest

import split as s


class Split(unittest.TestCase):
    def test_wave(self):
        n = 6
        x = [math.tau*i/n for i in range(n) for _ in range(n*n)]
        mass = [(1+.3*math.cos(t))/n**3 for t in x]
        green = s.a.Green(n)
        gx, gy, gz = s.spectral(green, mass)
        gain = math.exp(-(3*math.pi/n)**2)*(math.pi/n/math.sin(math.pi/n))**4
        for i, t in enumerate(x):
            self.assertAlmostEqual(gx[i], -.6*gain*math.sin(t), delta=1e-14)
            self.assertLess(math.hypot(gy[i], gz[i]), 1e-14)
        with self.assertRaises(ValueError):
            s.spectral(green, mass[:-1])

    def test_nyquist(self):
        # A transverse derivative survives on the longitudinal Nyquist plane.
        n = 6
        green = s.a.Green(n)
        # Remove the Gaussian attenuation to expose any mistaken plane deletion.
        index = (n//2)*n*n
        green.kernel = [-1. if i in (index+n, index+n*(n-1)) else 0. for i in range(n**3)]
        phase = [math.pi*i + math.tau*j/n for i in range(n) for j in range(n) for _ in range(n)]
        gx, gy, gz = s.spectral(green, [(1+.5*math.cos(t))/n**3 for t in phase])
        for i, t in enumerate(phase):
            self.assertAlmostEqual(gy[i], -math.pi*math.sin(t), delta=2e-14)
            self.assertEqual(gx[i], 0.)
            self.assertEqual(gz[i], 0.)

    def test_mixed_stencil(self):
        old, new = {0: 1.}, {0: .5, 1: .5}
        f, h = [[1., 5.], [2., 2.], [0., 0.]], [[3., 1.], [4., 4.], [0., 0.]]
        d, g, t = s.terms(old, new, f, h)
        self.assertEqual((d, g, t), ((.5, 2., 0.), (.5, 0., 0.), (1., 2., 0.)))
        self.assertEqual(s.terms(new, old, h, f), tuple(s.v.scalar(-1, v) for v in (d, g, t)))
        self.assertEqual(s.terms(old, old, f, h)[1], (0., 0., 0.))

    def test_mass_weights(self):
        zero = (0., 0., 0.)
        d, g, t = (6., 0., 0.), (-3., 0., 0.), (3., 0., 0.)
        rows = [(1., d, g, t, t), (3., zero, zero, zero, zero)]
        result = s.summary(rows)
        self.assertEqual(result["deposit_fraction"], 2.)
        self.assertEqual(result["total_rms"], 1.5)
        self.assertEqual(result["twice_cross"], -9.)
        self.assertEqual(result["maximum_replay_error"], 0.)
        self.assertIsNone(s.summary(rows[1:])["deposit_fraction"])
        with self.assertRaises(ValueError):
            s.summary([(0., d, g, t, t)])


if __name__ == "__main__":
    unittest.main()
