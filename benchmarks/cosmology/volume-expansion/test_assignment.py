"""Analytic controls for the post-run volume assignment account."""
import math
import unittest

import assignment as a


class Assignment(unittest.TestCase):
    def test_periodic_hats(self):
        self.assertEqual(a.hats(0., .5, 4), {3: .25, 0: .5, 1: .25})
        self.assertEqual(a.hats(1., .5, 4), a.hats(0., .5, 4))
        self.assertEqual(a.hats(-.0625, 0., 4), {3: .25, 0: .75})
        self.assertEqual(a.hats(.125, 1., 4), dict.fromkeys(range(4), .25))
        with self.assertRaises(ValueError):
            a.hats(.35, -.1, 4)
        # Uniform product cells tile even an incommensurate PM mesh.
        bodies = dict(zip(a.v.SPECIES, zip(*(a.v.initial("uniform", j) for j in range(27)))))
        rows = a.assignments(bodies, 7)
        for mass in a.deposit(rows["gas"], 7):
            self.assertAlmostEqual(mass, a.v.GAS / 7**3, delta=1e-17)

    def test_spectral_quadratic(self):
        n = 6
        green = a.Green(n)
        amplitude = .4
        wave = [amplitude*math.cos(math.tau*i/n) for i in range(n) for _ in range(n*n)]
        mass = [(1+x)/n**3 for x in wave]
        phi = green.potential(mass)
        gain = -math.exp(-(3*math.pi/n)**2)/(math.pi*(math.sin(math.pi/n)/(math.pi/n))**4)
        for expected, p in zip(wave, phi):
            self.assertAlmostEqual(p, expected*gain, delta=1e-14)
        self.assertAlmostEqual(a.v.dot(mass, phi)/2, amplitude**2*gain/4, delta=1e-14)
        with self.assertRaises(ValueError):
            green.potential(mass[:-1])

    def test_moving_assignment(self):
        # Two-node K = -I. Both the gas masses and one gas stencil change,
        # while the single particle shifts between distinct self energies.
        first, second, split = {0: 1.}, {1: 1.}, {0: .5, 1: .5}
        w0 = dict(gas=[(2., first), (1., second)], dm=[(1., split)])
        w1 = dict(gas=[(1., split), (2., second)], dm=[(1., second)])
        s0 = dict(deposited=-4.25, diagonal=-.25)
        s1 = dict(deposited=-6.25, diagonal=-.5)
        left = dict(a=.5, replay=s0), w0, [-2.5, -1.5], s0
        right = dict(a=1., replay=s1), w1, [-.5, -3.5], s1
        forward, backward = a.interval(left, right), a.interval(right, left)
        for key, value in dict(gas_transfer=.5625, gas_motion=.5625, dm_motion=.375,
                               diagonal_addback=-.1875, dm_net=.1875, pm_total=1.3125,
                               mixed_weight_potential=-.375, scale_covariance=.3125,
                               pm_face_minus_transfer=-.0625, pm_closure=0.,
                               archived_closure=0., face_closure=0.).items():
            self.assertEqual(forward[key], value, key)
            self.assertEqual(backward[key], -value, key)
        w1["dm"] = [(2., second)]
        with self.assertRaises(ValueError):
            a.interval(left, right)

    def test_point_diagonal(self):
        green = a.Green(6)
        k0, k1 = green.lag[0].real, green.lag[1].real
        self.assertLess(k0, k1)
        self.assertNotEqual(k1, 0.)
        # For a single point the entire PM energy cancels, including
        # the two off-node products of its half-weight stencil.
        for stencil, expected in (({0: 1.}, k0/2), ({0: .5, 1: .5}, (k0+k1)/4)):
            terms, _, _ = a.energy(green, dict(gas=[], dm=[(2., stencil)]))
            self.assertAlmostEqual(terms["deposited"], 4*expected, delta=1e-14)
            self.assertAlmostEqual(terms["diagonal"], 4*expected, delta=1e-14)
            self.assertAlmostEqual(terms["dm_pm"], 0., delta=1e-14)

    def test_short_pairs(self):
        def pair(x, y, n=30):
            return a.short_pairs([dict(x=x, y=0., z=0., mass=2.),
                                  dict(x=y, y=0., z=0., mass=3.)], n)

        u, count, r = pair(.95, .05)
        self.assertEqual(count, 1)
        self.assertAlmostEqual(r, .1, delta=1e-15)
        self.assertAlmostEqual(u, 6*(math.erfc(4)/.4-math.erfc(1)/.1), delta=1e-12)
        self.assertEqual(pair(0., .4), (0., 0, .4))
        with self.assertRaises(ValueError):
            pair(0., .001)
        with self.assertRaises(ValueError):
            pair(0., .1, 24)


if __name__ == "__main__":
    unittest.main()
