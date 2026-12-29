"""Analytic controls for matched faces, periodic impulses and signed density changes."""
import math
from types import SimpleNamespace
import unittest

import material as m
import support as s


class Support(unittest.TestCase):
    def test_projected_loads(self):
        # For masses 1,2,3,4 the cyclic consistent matrix sends (3,-3,6,0)
        # to (4.5,-.5,9,5). A pressure difference has zero total impulse.
        g, p = s.project([1., 2., 3., 4.], [4.5, -.5, 9., 5.], [0.]*4)
        m.check(g, [3., -3., 6., 0.], "unequal mass")
        m.check(p, [0.]*4, "zero pressure")
        # A constant nodal load and a Nyquist pressure difference are
        # eigenvectors on uniform layers, with eigenvalues m and m/3.
        g, p = s.project([2.]*4, [5.]*4, [2., -2., 2., -2.])
        m.check(g, [2.5]*4, "common gravity")
        m.check(p, [3., -3., 3., -3.], "pressure")
        self.assertAlmostEqual(s.pressure_acceleration(.25), -.018**2*.625*math.tau)
        self.assertEqual(s.pressure_acceleration(.5), 0.)
        with self.assertRaises(ValueError):
            s.project([1., 0., 1.], [0.]*3, [0.]*3)

    def test_temporal_weights(self):
        drifts = [1., 2., 4.]
        self.assertEqual(s.weights(drifts), [6.5, 5., 2.])
        # Unequal steps, a nonzero initial velocity jump and a reversing impulse.
        velocity = [.5, 1.5, -.5, 2.5]
        exact = sum(d*(u+v)/2 for d, u, v in zip(drifts, velocity, velocity[1:]))
        change = sum(w*(v-u) for w, u, v in zip(s.weights(drifts), velocity, velocity[1:]))
        self.assertEqual(exact, 6.)
        self.assertEqual(change+sum(drifts)*velocity[0], exact)
        with self.assertRaises(ValueError):
            s.weights([1., 0., 1.])

    def test_restriction(self):
        x = [.125, .25, .5, .75]
        cells = [SimpleNamespace(x=u, h=h, q=i, m=i+1)
                 for i, (u, h) in enumerate(zip(x, m.widths(x)))]
        self.assertEqual(s.restrict(cells, 2, 0), s.Interval(3., .375, 2.))
        self.assertEqual(s.restrict(cells, 2, 1), s.Interval(7., .625, -2.))
        self.assertEqual(s.restrict(cells, 1, 0), s.Interval(10., 1., 0.))
        with self.assertRaises(ValueError):
            s.restrict(cells, 3, 0)
        cells[-1].h += .125
        with self.assertRaises(ValueError):
            s.restrict(cells, 2, 1)

    def test_width_density_identity(self):
        first = s.Interval(2., .5, 0.)
        same = s.density_split(first, s.Interval(2.5, .625, 0.))
        self.assertEqual(same["rho"], 0.)
        self.assertEqual(same["rho_mass"], .8)
        self.assertEqual(same["rho_width"], -.8)
        compressed = s.density_split(first, s.Interval(2., .25, 0.))
        self.assertEqual(compressed["rho"], 4.)
        self.assertEqual(compressed["rho_relative"], 1.)
        self.assertEqual(compressed["rho_width"], 4.)
        # A measured endpoint shift on a matched material support must
        # agree with both the measured velocity increment and its load split.
        labels = [m.label(i/4) for i in range(4)]
        x = [i/4 for i in range(4)]
        q = [(u-v)/2 for u, v in zip(x, labels)]
        mass = [m.GAS*w for w in m.widths(labels)]

        def cells(pos, vel):
            return [SimpleNamespace(x=a, q=b, h=c, m=d)
                    for a, b, c, d in zip(pos, vel, m.widths(pos), mass)]

        def trace(dq, recorded):
            end = [u+v for u, v in zip(q, dq)]
            y = [a+(b+c)/16 for a, b, c in zip(x, q, end)]
            return s.History(labels, [cells(x, q), cells(y, end)], [SimpleNamespace(drift=.125)],
                             [s.Impulse(dq, recorded, [0.]*4)], [0.]*4)

        zero = [0.]*4
        move = [0., .125, 0., -.125]
        start = trace(zero, zero)
        row = s.layer(start, trace(move, move), 4, 0)
        self.assertAlmostEqual(row["width"], 1/128)
        self.assertEqual(row["gravity"], 1/128)
        self.assertLess(row["rho"], 0.)
        with self.assertRaises(ValueError):
            s.layer(start, trace(move, zero), 4, 0)

    def test_reflected_extrema(self):
        peaks = s.extrema([1., -4., 3., 3., -4.+1e-14, 1.])
        self.assertEqual(peaks["absolute"], peaks["minimum"])
        self.assertEqual(peaks["minimum"]["i"], 1)
        self.assertEqual(peaks["minimum"]["mirror"], 4)
        self.assertEqual(peaks["minimum"]["mirror_value"], -4.+1e-14)
        self.assertEqual(peaks["maximum"], dict(i=2, value=3., mirror=3, mirror_value=3.))


if __name__ == "__main__":
    unittest.main()
