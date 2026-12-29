"""Small analytical controls for the material-layer replay."""
from hashlib import sha256
import math
import unittest

import material as m


def uniform(n=4):
    x = [i/n for i in range(n)]
    gas, dust = [m.GAS/n]*n, [m.DM/n]*n
    fg, fd = m.field(x, gas, x, dust)
    pressure = m.K0*m.GAS**m.GAMMA
    heat = pressure/(m.GAMMA-1)
    cells = [m.Gas(u, 0., 1/n, gas[i], m.GAS, pressure, m.K0, heat/n, 0., *fg[i])
             for i, u in enumerate(x)]
    points = [m.Point(u, 0., dust[i], *fd[i]) for i, u in enumerate(x)]
    binding = math.fsum(u.m*u.avg+p.m*p.phi for u, p in zip(cells, points))/2
    return m.State(m.A0, binding, 0., 0., heat, 0., 0., cells, points)


class Material(unittest.TestCase):
    def test_spline(self):
        # Directly project a uniform spherical shell instead of evaluating H.
        for r in (0., .023, m.R/2, .11, m.R, .31, .5):
            cuts = sorted({0., .5, min(1., r/m.R), 1.})
            phi = force = 0.
            for a, b in zip(cuts, cuts[1:]):
                for t, w in m.rule(8):
                    u = a+t*(b-a)
                    radius = u*m.R
                    dm = w*(b-a)*u*u*(32-192*u**2+192*u**3 if u < .5 else 64*(1-u)**3)
                    distance = r if r >= radius else (r*r+radius*radius)/(2*radius)
                    phi += dm*(distance-r*r-radius**2/3-1/6)
                    force += dm*(2*r-min(1., r/radius))
            for sign in (-1, 1):
                k = m.kernel(1+sign*r)
                self.assertAlmostEqual(k[0], math.tau*phi, delta=1e-12)
                self.assertAlmostEqual(k[1], sign*math.tau*force, delta=1e-12)
        # Integrating each lower primitive must recover the next at both spline joins.
        for a, b in ((0., m.R/2), (m.R/2, m.R), (m.R, .5)):
            for j in (2, 3):
                low = 0 if j == 2 else 2
                integral = (b-a)*math.fsum(w*m.kernel(a+t*(b-a))[low] for t, w in m.rule(8))
                self.assertAlmostEqual(m.kernel(b)[j]-m.kernel(a)[j], integral, delta=1e-14)

    def test_field(self):
        x, y = [.03, .17, .56, .8], [.08, .3, .7, .89]
        gas, dust = [.003, .005, .006, .004], [.013, .023, .017, .024]

        def energy(a, b):
            g, p = m.field(a, gas, b, dust)
            return math.fsum(u*f[1]+v*r[0] for u, f, v, r in zip(gas, g, dust, p))/2

        g, p = m.field(x, gas, y, dust)
        net = math.fsum(f[2]+f[3]+d[1] for f, d in zip(g, p))
        self.assertAlmostEqual(net, 0., delta=1e-14)
        for i in range(len(x)):
            for z, force in ((x, g[i][2]+g[i-1][3]), (y, p[i][1])):
                saved = z[i]
                z[i] = saved-1e-6
                left = energy(x, y)
                z[i] = saved+1e-6
                right = energy(x, y)
                z[i] = saved
                self.assertAlmostEqual((left-right)/2e-6, force, delta=1e-10)
        with self.assertRaises(ValueError):
            m.field([0., .2, .2, .5], gas, y, dust)

    def test_thermodynamics(self):
        a = uniform()
        u = a.gas[0]
        for ratio in (1., 1.+1e-12, .8, 1.5):
            v = u._replace(h=ratio*u.h)
            pressure = m.pressure_star(u, v)
            self.assertGreater(pressure, 0.)
            self.assertAlmostEqual(u.internal-pressure*(v.h-u.h),
                                   u.internal*ratio**(1-m.GAMMA), delta=1e-18)
        self.assertAlmostEqual(m.pressure_star(u, u), u.p, delta=1e-18)
        self.assertTrue(m.boundary(a, a)["physical_pass"])
        damaged = a._replace(gas=[u._replace(m=u.m+.001)]+a.gas[1:])
        with self.assertRaises(ValueError):
            m.boundary(damaged, a)

    def test_step(self):
        # Equally spaced particles at the gas faces. Opposing loads cancel on each vertex.
        a = uniform()
        info = m.Step(*m.factors(1, 192), 1., 0., 0., 0., 0., 0., 0., 0.)
        b = a._replace(a=info.b)
        left, right = m.boundary(a, a), m.boundary(b, a)
        loads = [m.Load(u.p, u.left, u.right, p.force) for u, p in zip(a.gas, a.dm)]
        step = m.advance(a, b, left, right, info, loads)
        self.assertLess(step["impulse_max"], 1e-14)
        for changed in (info._replace(expansion=1e-9), info._replace(iterations=33.),
                        info._replace(quadrature=2e-11)):
            with self.assertRaises(ValueError):
                m.advance(a, b, left, right, changed, loads)
        with self.assertRaises(ValueError):
            m.advance(a, b, left, right, info, [loads[0]._replace(left=.1)]+loads[1:])
        crossed = b._replace(gas=[b.gas[0]._replace(q=.001)]+b.gas[1:])
        with self.assertRaises(ValueError):
            m.advance(a, crossed, left, right, info, loads)
        self.assertEqual(m.decreases([dict(v=v, profile_max_abs={"q": abs(v)}) for v in (2, -1, 1)]),
                         dict(v=[True, False], profile_max_abs={"q": [True, False]}))

    def test_archive(self):
        binary, body = "a"*64, b"END 1\n"
        job = dict(args=["./solver", "material", "16", "192"], cpu=1, threads=1, memory="2Gi",
                   inputs={"solver": binary}, trailing_lfs_removed=1, return_code=0,
                   archived_sha256=sha256(body).hexdigest(), output_sha256=sha256(body+b"\n").hexdigest())
        self.assertEqual(m.verified(body, job, binary, 16, 192), "END 1\n")
        for change in (dict(return_code=1), dict(inputs={"solver": "b"*64}),
                       dict(args=job["args"][:-1]), dict(archived_sha256="b"*64),
                       dict(threads=4), dict(trailing_lfs_removed=0)):
            with self.assertRaises(ValueError):
                m.verified(body, dict(job, **change), binary, 16, 192)
        for line in ("", "INITIAL 0 inf", "INITIAL 1 1", "INITIAL 0 1 1"):
            with self.assertRaises(ValueError):
                m.Reader(line).row("INITIAL 0", 1)


if __name__ == "__main__":
    unittest.main()
