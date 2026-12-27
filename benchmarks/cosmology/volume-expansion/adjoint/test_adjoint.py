"""Synthetic checks of the frozen gravity comparison. No archive required."""
import itertools
import math
import unittest

import adjoint as a


def grid():
    planes = ((0.09, 0.39, 0.79), (0.13, 0.51, 0.86), (0.21, 0.46, 0.91))
    masses = [(1+0.2*math.cos(1.7*i))/270 for i in range(a.N)]
    return a.Grid(planes, masses, [(0.92, 0.11, 0.15), (0.17, 0.65, 0.28)], [0.07, 0.03])


def slabs():
    planes = [[1/6, 1/2, 5/6]]*3
    return a.Grid(planes, [(1., 3., 2.)[i % 3]/27 for i in range(a.N)], [a.ZERO], [0.1])


def gas_rate(g, q, phi):
    return a.derivative(g, q, g.flow(q), {key: a.zeros(len(q)) for key in a.COMPONENTS},
                        {"gp": phi})["gp"]


class Adjoint(unittest.TestCase):
    def test_mode(self):
        # Sum both signs explicitly, with a second particle and no point diagonal.
        g = grid()
        energies, physical, potentials, _ = a.spectral(g, 1)
        u, fx, phi = [], [], []
        for l in itertools.product((-1, 0, 1), repeat=3):
            if l == (0, 0, 0):
                continue
            k = [2*math.pi*j for j in l]
            k2 = sum(t*t for t in k)
            green = -4*math.pi*math.exp(-k2/400)/k2
            phase = sum(t*(x-y) for t, x, y in zip(k, *g.points))
            u.append(green*0.07*0.03*math.cos(phase))
            fx.append(green*0.07*0.03*k[0]*math.sin(phase))
            volume = math.prod(math.sin(t*h/2)/(t*h/2) if t else 1.
                               for t, h in zip(k, g.w[0]))
            for m, x in zip((0.07, 0.03), g.points):
                angle = sum(t*(b-c) for t, b, c in zip(k, g.c[0], x))
                phi.append(green*volume*m*math.cos(angle))
        self.assertAlmostEqual(energies["pp"], math.fsum(u), delta=1e-14)
        self.assertAlmostEqual(physical["pp"][a.N][0], math.fsum(fx), delta=1e-14)
        self.assertAlmostEqual(potentials["gp"][0], math.fsum(phi), delta=1e-14)
        one = a.Grid(g.planes, g.mass[:a.N], g.points[:1], [0.07])
        self.assertAlmostEqual(a.spectral(one, 1, True)["pp"], 0., delta=1e-16)

    def test_moving_shape(self):
        # Only the nine faces between planes 0 and 1 have nonzero trace.
        # Their total area is one. B=1-3 and s=(1+3)/2 give a negative rate.
        g = slabs()
        q = [[(1., 3., -1.)[i % 3], 0., 0.] for i in range(a.N)]+[a.ZERO]
        phi = [0.]*len(q)+[float(i % 3 == d == 0) for i, _, d, _ in g.faces]
        rate = gas_rate(g, q, phi)
        self.assertAlmostEqual(rate["shape"], -4., delta=1e-13)
        self.assertEqual(rate["mass"], 0.)
        force = a.scatter(g, phi)
        self.assertAlmostEqual(a.power(force, q), 4., delta=1e-13)
        self.assertAlmostEqual(force[0][0], 1/9, delta=1e-14)
        self.assertAlmostEqual(force[1][0], 1/9, delta=1e-14)
        self.assertEqual(force[2][0], 0.)
        self.assertEqual(a.power(a.scatter(g, phi, True), q), 0.)

    def test_relative_flux(self):
        g = slabs()
        q = a.zeros(len(g.mass))
        q[0][0] = 1.
        phi = [0.]*(len(q)+len(g.faces))
        phi[1] = 1.
        rate = gas_rate(g, q, phi)
        flux = 4/81*2/math.log(3)
        self.assertAlmostEqual(rate["mass"], flux, delta=1e-14)
        self.assertAlmostEqual(rate["shape"], 3/162, delta=1e-14)
        self.assertAlmostEqual(a.power(a.scatter(g, phi), q), -flux-3/162, delta=1e-14)
        self.assertAlmostEqual(a.power(a.scatter(g, phi, True), q), -1/18, delta=1e-14)
        self.assertEqual(a.logmean(3., 3.), 3.)

    def test_self_cross(self):
        g = grid()
        q = [tuple(0.04*math.sin(0.73*i+d) for d in a.AXES) for i in range(len(g.mass))]
        report = a.audit(g, q, [0.1]*a.N, 0.25, a.spectral(g, 2), 2)
        for key in a.COMPONENTS:
            measured = report["unscaled"][key]
            self.assertGreater(abs(measured["rate"]), 1e-12)
            self.assertAlmostEqual(measured["extrapolated"], measured["rate"], delta=2e-11)
            self.assertAlmostEqual(report["methods"]["moving"][key]["residual"], 0., delta=1e-13)
        for key in ("gg", "gp"):
            self.assertGreater(report["unscaled"][key]["abs_shape"], 1e-12)
            self.assertGreater(report["unscaled"][key]["abs_mass"], 1e-12)
        for method in ("laboratory", "physical"):
            self.assertGreater(abs(report["methods"][method]["gp"]["residual"]), 1e-12)
        self.assertGreater(report["methods"]["laboratory"]["gp"]["dm"]["error_rms"], 1e-12)
        self.assertEqual(report["methods"]["moving"]["gp"]["dm"]["error_rms"], 0.)

    def test_boost(self):
        # Rigidly shift the entire pattern, crossing a seam without relabelling.
        g = grid()
        q = [(0.25, -0.5, 0.125)]*len(g.mass)
        other = g.shifted(q, g.flow(q), 1.)
        self.assertGreater(other.planes[0][-1], 1.)
        old, new = a.spectral(g, 2), a.spectral(other, 2)
        for key in a.COMPONENTS:
            self.assertAlmostEqual(old[0][key], new[0][key], delta=1e-14)
        for b, fields in ((g, old), (other, new)):
            for forces in a.operators(b, *fields[1:]).values():
                self.assertAlmostEqual(a.power(a.combine(forces), q), 0., delta=1e-13)
            for record in a.derivative(b, q, b.flow(q), *fields[1:3]).values():
                self.assertAlmostEqual(record["rate"], 0., delta=1e-13)
                self.assertAlmostEqual(record["abs_mass"], 0., delta=1e-13)

    def test_entropy(self):
        g = grid()
        f = [(0.15, 0.02, -0.17)]*a.N
        q = [(0.25, -0.125, 0.5)]*len(g.mass)
        result = a.kinetic(g, q, [0.001]*a.N, f, 0.25)
        expected = 0.
        for m, v, force in zip(g.mass, q, f):
            old = [m*x for x in v]
            new = [x+2**-14*y for x, y in zip(old, force)]
            expected += sum(x*x-y*y for x, y in zip(new, old))/(2*m)
        self.assertAlmostEqual(result["gas_kinetic_work"], expected, delta=1e-16)
        self.assertLess(result["max_log_entropy_change"], 1e-12)
        self.assertLess(result["max_pressure_error"], 1e-12)

    def test_bad_data(self):
        g = grid()
        with self.assertRaises(ValueError):
            a.Grid([(0., 0., 0.)]*3, g.mass[:a.N], g.points, g.mass[a.N:])
        with self.assertRaises(ValueError):
            a.Grid(g.planes, [-1.]*a.N, g.points, g.mass[a.N:])
        with self.assertRaises(ValueError):
            g.flow([a.ZERO]*a.N)
        with self.assertRaises(ValueError):
            g.flow([(0., math.nan, 0.)]*len(g.mass))
        with self.assertRaises(ValueError):
            a.logmean(0., 1.)
        with self.assertRaises(ValueError):
            a.kinetic(g, [a.ZERO]*len(g.mass), [0.]*a.N, [a.ZERO]*a.N, 1.)


if __name__ == "__main__":
    unittest.main()
