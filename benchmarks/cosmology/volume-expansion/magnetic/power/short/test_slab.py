"""Manufactured short projection and accounting checks for separate REANA jobs."""

import math
import unittest

from probe import fixed, planes
from slab import CUTOFF, H, Project, kernel


class Slab(unittest.TestCase):
    def test_constant_sphere(self):
        p = Project(1, potential=lambda _: 1.)
        for z in (-.6, -.2, 0., .02, .38, .4):
            u = min(abs(z), CUTOFF)
            area, primitive = p.edge(z)
            self.assertAlmostEqual(area, math.pi*(CUTOFF**2-u*u), places=14)
            cap = math.pi*(CUTOFF**2*u-u**3/3)
            self.assertAlmostEqual(primitive, math.copysign(cap,z), places=14)
        v, force = p.pair(.5, 1.)
        self.assertAlmostEqual(v, 4*math.pi*CUTOFF**3/3, places=14)
        self.assertAlmostEqual(force, 0., places=14)

    def test_spline(self):
        self.assertTrue(math.isfinite(kernel(0.)))
        self.assertEqual(kernel(CUTOFF),0.)
        for x in (H/2, H, CUTOFF):
            self.assertAlmostEqual(kernel(math.nextafter(x, 0.)), kernel(x), places=11)

    def test_force(self):
        p = Project(4)
        for x in (.003, .05, .125, .45, -.03):
            _, force = p.pair(x,.25)
            h = 2e-6
            def value(j):
                return p.pair(x+j*h,.25)[0]
            slope = (value(-2)-8*value(-1)+8*value(1)-value(2))/(12*h)
            self.assertAlmostEqual(force,-slope,delta=2e-10)
            other = p.pair(x+1.,.25)
            self.assertAlmostEqual(other[1], force, places=12)

    def test_reciprocal(self):
        p = Project(2)
        gas = [dict(x=.25, width=.5, mass=.5),dict(x=.75, width=.5, mass=.5)]
        both = p.field(gas,fixed(3))
        self.assertAlmostEqual(.5*sum(both["gas"]), 0., places=14)
        for f in both["dm"]:
            self.assertAlmostEqual(f,0.,places=14)
        self.assertAlmostEqual(both["u"],p.field(gas,fixed(15))["u"],places=14)

    def test_split(self):
        p = Project(2)
        a = [dict(x=.99,width=.22,mass=.3)]
        b = [dict(x=.01,width=.18,mass=.35)]
        x,y = [dict(x=.12,mass=.5)], [dict(x=.123,mass=.5)]
        parts = p.changes(a,b,x,y)
        self.assertAlmostEqual(sum(parts.values()),p.field(b,y)["u"]-p.field(a,x)["u"],places=14)
        for k,r in p.changes(b,a,y,x).items():
            self.assertAlmostEqual(parts[k],-r,places=14)
        with self.assertRaises(ValueError):
            p.changes(a,b,x,[dict(x=.123,mass=.6)])

    def test_geometry(self):
        rows = [dict(id=i, x=.1, mass=.01, vx=0.,vy=0.,vz=0.,gx=0.,gy=0.,gz=0.)
                for i in range(9)]
        rows[-1]["vy"] = 1e-4
        with self.assertRaisesRegex(ValueError, "planar"):
            planes(rows,1,.1,False)
        with self.assertRaisesRegex(ValueError, "budget"):
            Project(1,limit=1).pair(0.,.1)


if __name__ == "__main__":
    unittest.main()
