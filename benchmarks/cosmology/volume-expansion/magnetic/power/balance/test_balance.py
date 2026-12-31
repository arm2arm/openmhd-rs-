"""Independent manufactured checks for separate REANA workflows."""

from math import fsum, pi
import unittest

from balance import Layers, chord, face_changes, face_mass, predict
from planar import Body, Operator, Sample, displacement, energy
from slab import CUTOFF


class Balance(unittest.TestCase):
    def test_constant(self):
        p = Layers(1, potential=lambda _: 1.)
        for x in (0., .02, .38, .4, .45, .9):
            u = min(x, CUTOFF)
            expected = pi*(.5*CUTOFF**2*u**2-u**4/12)
            expected += (x-u)*2*pi*CUTOFF**3/3
            for z in (x, -x):
                self.assertAlmostEqual(p.second(z), expected, delta=1e-14)
        # Every separation in this rectangle is inside the support.
        x,w,v = .08,.22,.11
        expected = pi*(CUTOFF**2-x*x-(w*w+v*v)/12)
        self.assertAlmostEqual(p.rectangle(x,w,v), expected, delta=1e-14)

    def test_derivatives(self):
        p = Layers(4)
        for source in (Body(.97,.03,.18), Body(.97,.03)):
            x,w,h = .024,.21,1e-5
            r = p.target(Body(x,.01,w),source)
            def value(i,j):
                return p.target(Body(x+i*h,.01,w+j*h),source).phi
            dx = (value(-2,0)-8*value(-1,0)+8*value(1,0)-value(2,0))/(12*h)
            dw = (value(0,-2)-8*value(0,-1)+8*value(0,1)-value(0,2))/(12*h)
            self.assertAlmostEqual(dx,-r.binding,delta=1e-10)
            self.assertAlmostEqual(dw,r.width,delta=1e-10)
            other = p.target(source,Body(x,.01,w))
            self.assertAlmostEqual(r.binding,-other.binding,delta=1e-13)
            self.assertAlmostEqual(r.phi,other.phi,delta=1e-14)

    def test_uniform(self):
        p = Layers(4)
        state = [Body((i+.5)/6, .02/6, 1/6) for i in range(6)]+[Body(.981,.04)]
        result = p.solve(state,6)
        mean = 2*p.edge(CUTOFF)[1]
        self.assertAlmostEqual(energy(state,result["sg"]), .5*.02**2*mean, delta=1e-14)
        self.assertAlmostEqual(energy(state,result["sx"]), .02*.04*mean, delta=1e-14)
        for field in result["sg"]:
            self.assertAlmostEqual(field.width,0.,delta=1e-13)
            self.assertAlmostEqual(field.binding,0.,delta=1e-13)
        self.assertAlmostEqual(result["sx"][-1].binding,0.,delta=1e-13)

    def test_faces(self):
        pairs = set()
        for i in range(27):
            for stride in (1,3,9):
                j = i+stride if i//stride % 3 < 2 else i-2*stride
                pairs.add(tuple(sorted((i,j))))
        faces = [(i,j,.01 if (i,j)==(0,2) else 0.) for i,j in pairs]
        a = [dict(mass=.1) for _ in range(27)]
        b = [dict(mass=.1) for _ in range(27)]
        b[0]["mass"], b[2]["mass"] = .09,.11
        face_changes(3,faces,a,b,.01)
        samples = [Sample(x,0.,0.,0.) for x in (5.,2.,1.)]
        self.assertAlmostEqual(face_mass(3,faces,samples),-.04)
        with self.assertRaisesRegex(ValueError, "signed incidence"):
            face_changes(3,faces,b,a,.01)
        with self.assertRaisesRegex(ValueError, "inventory"):
            face_changes(3,faces[:-1],a,b,.01)

    def test_chord(self):
        start = [Body(.1,.011,.2), Body(.37,.012,.34), Body(.77,.015,.46),
                 Body(.98,.04)]
        end = [Body(.10002,.01099,.20004), Body(.37002,.01201,.33996),
               Body(.77,.015,.46), Body(.98001,.04)]
        v = [displacement(a,b) for a,b in zip(start,end)]
        p = Layers(4)
        op = Operator(3)
        f = [{**op.solve(s), **p.solve(s,3)} for s in (start,end)]
        for k,r in chord(3,start,v,[(0,1,.00001)],op,p,8).items():
            self.assertAlmostEqual(r.pop("face"),r["mass"],delta=1e-14)
            actual = energy(end,f[1][k])-energy(start,f[0][k])
            self.assertAlmostEqual(fsum(r.values()), actual, delta=1e-14)

    def test_partial(self):
        x = predict(dict(centroid=3., mass=-1., width=-2., gather=.5), .1, .6)
        self.assertFalse(x["passes"]["CM"])
        self.assertFalse(x["passes"]["CMS"])
        self.assertTrue(x["passes"]["full"])
        self.assertAlmostEqual(x["residual"]["CM"],-1.4)


if __name__ == "__main__":
    unittest.main()
