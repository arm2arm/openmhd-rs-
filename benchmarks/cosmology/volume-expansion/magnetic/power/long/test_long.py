"""Independent checks for the planar PM binding reader."""

import math
import unittest

from long_work import derivative
from planar import (N, TABLE, Body, Operator, cuts, displacement, dot, energy,
                    integrate, move, row, slope)


class Long(unittest.TestCase):
    def test_wave(self):
        for j in (1, 4, N//2):
            k = 2*math.pi*j
            # A cosine or sine of amplitude one sampled on the mesh.
            a = k/(2*N)
            phi = -4*math.pi/(k*k)*math.exp(-(.05*k)**2)*(a/math.sin(a))**4
            pot = math.fsum(t[0]*math.cos(k*i/N) for i,t in enumerate(TABLE))/N
            acc = math.fsum(t[1]*math.sin(k*i/N) for i,t in enumerate(TABLE))/N
            self.assertAlmostEqual(pot, phi, delta=1e-14)
            self.assertAlmostEqual(acc, k*phi if j != N//2 else 0., delta=1e-14)

    def test_wrap(self):
        w, dx, dw = row(0., 2/N)
        self.assertAlmostEqual(w[0], .5)
        for i in (-1, 1):
            self.assertAlmostEqual(w[i], .25)
            self.assertAlmostEqual(dx[i], i*N/2)
            self.assertAlmostEqual(dw[i], N/8)
        self.assertAlmostEqual(dw[0], -N/4)
        for r,s in zip(row(-.019, .147), row(.981, .147)):
            self.assertLess(max(abs(a-b) for a,b in zip(r,s)), 1e-12)

    def test_uniform(self):
        bodies = [Body((i+.5)/6, .01, 1/6) for i in range(6)]+[Body(.333, .08)]
        for field in Operator(6).solve(bodies).values():
            self.assertAlmostEqual(energy(bodies, field), 0., delta=1e-16)
            self.assertAlmostEqual(field[-1].spectral, 0., delta=1e-14)
            self.assertAlmostEqual(math.fsum(b.mass*s.spectral for b,s in zip(bodies,field)),
                                   0., delta=1e-15)

    def test_rigid(self):
        state = [Body(.1, .02, .2), Body(.41, .04, .29), Body(.997, .03)]
        op = Operator(2)
        q = [.03, -.09, .12]
        result = derivative(op, state, q)
        for key,f in op.solve(state).items():
            self.assertAlmostEqual(result[key], -dot(q,[s.binding*b.mass
                                   for s,b in zip(f,state)]), delta=1e-11)
            self.assertAlmostEqual(sum(s.spectral*b.mass for s,b in zip(f,state)),
                                   0., delta=1e-15)

    def test_shape(self):
        b = [Body(.11,.017,.24), Body(.43,.025,.32), Body(.922,.03)]
        v = [Body(0.,.002,.021), Body(0.,-.002,-.021), Body(0.,0.)]
        op = Operator(2)
        h = 1e-5
        plus, minus = [move(b,v,t) for t in (h,-h)]
        hi, lo = op.solve(plus), op.solve(minus)
        for k,f in op.solve(b).items():
            rate = slope(2,b,f,v)
            fd = (energy(plus,hi[k])-energy(minus,lo[k]))/(2*h)
            self.assertAlmostEqual(fd, rate["mass"]+rate["width"], delta=1e-11)

    def test_crossing(self):
        b = [Body(.96,.02,.2), Body(.25,.03,.33), Body(.994,.05)]
        c = [Body(.015,.021,.19), Body(.22,.029,.35), Body(.007,.05)]
        v = [displacement(a,z) for a,z in zip(b,c)]
        op = Operator(2)
        knots = cuts(b,v)
        self.assertGreater(len(knots), 4)
        left, right = op.solve(b), op.solve(c)
        for k,r in integrate(op,b,v,knots,8).items():
            self.assertAlmostEqual(math.fsum(r.values()), energy(c,right[k])-energy(b,left[k]),
                                   delta=1e-14)

    def test_rejection(self):
        with self.assertRaises(ValueError):
            row(0., 0.)
        with self.assertRaises(ValueError):
            row(.5, -.2)
        with self.assertRaisesRegex(ValueError, "crossed"):
            derivative(Operator(1), [Body(.1,.02,.2),Body(.5-1e-8,.05)], [0.,1.])
        op = Operator(1)
        op.calls = 256
        with self.assertRaisesRegex(ValueError, "budget"):
            op.solve([Body(.1,.02,.2),Body(.49,.05)])


if __name__ == "__main__":
    unittest.main()
