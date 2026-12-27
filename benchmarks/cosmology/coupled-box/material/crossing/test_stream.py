"""Small analytic controls for the coupled stream audit."""
import math
import unittest

import stream as s
import material as m


def uniform(y=(0., .25, .5, .75)):
    """Uniform gas and symmetric point sources in their original label order."""
    n = len(y)
    x = [i/n for i in range(n)]
    gas, dust = [m.GAS/n]*n, [m.DM/n]*n
    fg, fd = m.field(x, gas, list(y), dust)
    p = m.K0*m.GAS**m.GAMMA
    internal = p/(m.GAMMA-1)
    cells = [m.Gas(u, 0., 1/n, gas[i], m.GAS, p, m.K0, internal/n, 0., *fg[i])
             for i, u in enumerate(x)]
    points = [m.Point(u, 0., dust[i], *fd[i]) for i, u in enumerate(y)]
    binding = math.fsum(u.m*u.avg+v.m*v.phi for u, v in zip(cells, points))/2
    return m.State(m.A0, binding, 0., 0., internal, 0., 0., cells, points)


def stationary():
    a = uniform()
    step = m.Step(*m.factors(1, 192), 1., 0., 0., 0., 0., 0., 0., 0.)
    b = a._replace(a=step.b)
    loads = [m.Load(u.p, u.left, u.right, p.force) for u, p in zip(a.gas, a.dm)]
    return a, b, step, loads


class Stream(unittest.TestCase):
    def test_pressure(self):
        u = uniform().gas[0]
        width, dt = .75*u.h, .5
        r = (width/u.h)**(-2/3)
        q = 2*u.m/(u.h+width)*((u.h-width)/dt)**2
        heat = q*(u.h-width)
        extra = 2*r*heat/(1+r)
        internal = r*u.internal+extra
        v = u._replace(h=width, internal=internal, p=(m.GAMMA-1)*internal/width)
        p, measured, excess, ratio, error, work = s.layer(u, v, dt)
        self.assertAlmostEqual(measured, heat, delta=1e-16)
        self.assertAlmostEqual(excess, extra, delta=1e-16)
        self.assertGreater(excess, measured)
        self.assertAlmostEqual(u.internal+p*(u.h-width), internal, delta=1e-16)
        self.assertAlmostEqual(ratio, 1+2*heat/((1+r)*u.internal), delta=1e-12)
        self.assertLess(error, 1e-12)
        self.assertLess(work, 1e-14)
        with self.assertRaises(ValueError):
            s.layer(u, v._replace(internal=r*u.internal+heat), dt)

    def test_adiabat(self):
        u = uniform().gas[0]
        for width in (u.h, u.h+1e-14, 1.5*u.h):
            internal = u.internal*(width/u.h)**(1-m.GAMMA)
            v = u._replace(h=width, internal=internal, p=(m.GAMMA-1)*internal/width)
            p, heat, excess, ratio, _, _ = s.layer(u, v, .25)
            self.assertEqual((heat, excess), (0., 0.))
            self.assertAlmostEqual(ratio, 1., delta=1e-14)
            self.assertAlmostEqual(p, m.pressure_star(u, v), delta=1e-14)
            for sign in (-1, 1):
                with self.assertRaises(ValueError):
                    s.layer(u, v._replace(p=v.p*(1+sign*3e-10)), .25)

    def test_order(self):
        old = uniform()
        for y, expected in (((0., .5, .5, .5), 0.), ((0., .75, .5, .25), -.25)):
            changed = uniform(y)
            self.assertEqual(s.boundary(changed, old)["dm_min_spacing"], expected)
            # The earlier smooth experiment still requires ordered particles.
            with self.assertRaises(ValueError):
                m.boundary(changed, old)
        with self.assertRaises(ValueError):
            s.boundary(old._replace(gas=[old.gas[1], *old.gas[1:]]), old)
        with self.assertRaises(ValueError):
            s.boundary(old._replace(dm=[old.dm[0]._replace(x=math.inf), *old.dm[1:]]), old)

    def test_labels(self):
        old, _, step, loads = stationary()
        # Permuting equal masses preserves their unordered point catalogue
        # and endpoint potential energy, but violates the recorded drift.
        swapped = uniform((0., .75, .5, .25))._replace(a=step.b)
        left = s.boundary(old, old)
        right = s.boundary(swapped, old)
        self.assertAlmostEqual(left["binding"], right["binding"], delta=1e-14)
        with self.assertRaises(ValueError):
            s.advance(old, swapped, left, right, step, loads)
        bad = [old.dm[0]._replace(m=old.dm[0].m*2), *old.dm[1:]]
        with self.assertRaises(ValueError):
            s.boundary(old._replace(dm=bad), old)

    def test_step(self):
        a, b, step, loads = stationary()
        left, right = s.boundary(a, a), s.boundary(b, a)
        result = s.advance(a, b, left, right, step, loads)
        self.assertEqual((result["heat"], result["excess_internal"]), (0., 0.))
        for name in ("work_chain", "mech_residual", "expansion_residual", "impulse_max"):
            self.assertLess(abs(result[name]), 1e-14)
        for change in (dict(iterations=33.), dict(dq=1e-12), dict(mech=1e-8), dict(quadrature=2e-11)):
            with self.assertRaises(ValueError):
                s.advance(a, b, left, right, step._replace(**change), loads)
        for change in (dict(pressure=1.), dict(dm=.5), dict(left=.25)):
            with self.assertRaises(ValueError):
                s.advance(a, b, left, right, step, [loads[0]._replace(**change), *loads[1:]])

    def test_support(self):
        u = uniform().gas[0]
        # Shift the shared face of the first two material intervals.
        x = [i/32 for i in range(32)]
        x[2] += 1/64
        gas = [u._replace(x=y, h=h, m=m.GAS/32) for y, h in zip(x, m.widths(x))]
        result = s.support(gas)
        self.assertEqual(len(result["width"]), 16)
        self.assertEqual(result["width"][:2], [5/64, 3/64])
        self.assertAlmostEqual(result["density"][0]/m.GAS, 4/5)
        self.assertAlmostEqual(result["density"][1]/m.GAS, 4/3)
        gas[-1] = gas[-1]._replace(h=.1)
        with self.assertRaises(ValueError):
            s.support(gas)

    def test_schedule(self):
        for n, c, e in ((8, 192, 98), (64, 768, 192), (32, 384, 99)):
            with self.assertRaisesRegex(ValueError, "unsupported stream"):
                s.read("", n, c, e)
        for tag in ("MATERIAL_V1 16 192 98", "STREAM_V1 16 192 1", "STREAM_V1 16 384 196"):
            with self.assertRaisesRegex(ValueError, "expected STREAM_V1"):
                s.read(tag+" 0 0 0", 16, 192, 98)
        header = f"STREAM_V1 16 384 196 {m.EPS} {m.GAMMA} {m.K0}"
        with self.assertRaisesRegex(ValueError, "expected INITIAL 0"):
            s.read(header+"\nEND 196\n", 16, 384, 98)


if __name__ == "__main__":
    unittest.main()
