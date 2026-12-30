"""Independent limits and radial shell integration for the slab diagnostic."""
from math import fsum, pi
import unittest

import opening
import slab


class Slab(unittest.TestCase):
    def test_primitive(self):
        self.assertEqual(slab.primitive(0.), 0.)
        x = opening.LARGE*(1.-1.e-9)
        self.assertAlmostEqual(slab.primitive(x), pi*opening.SMALL*31/70, places=14)
        self.assertAlmostEqual(slab.primitive(-x), slab.primitive(x), places=14)
        self.assertEqual(slab.integral(.1, .2, .5), 0.)

    def test_radial(self):
        # Integrate the point force first in polar angle, then in radius
        # by a composite Simpson rule independent of the plane primitive.
        for left, right, source in ((.25, .375, .25), (.25, .375, .32), (.25, .3125, .41)):
            u, v = source-right, source-left
            def radial(r):
                if not r:
                    return 0.
                def cap(x):
                    return max(-1., min(1., x/r))
                mass = opening.shell(r/opening.LARGE, min(1., r/opening.SMALL))
                return pi*mass*(cap(v)**2-cap(u)**2)
            bounds = sorted({0., opening.SMALL/2, opening.SMALL, opening.LARGE, abs(u), abs(v)})
            terms = []
            for a, b in zip(bounds, bounds[1:]):
                h = (b-a)/512
                terms.append(h/3*(radial(a)+radial(b)+fsum(
                    (2+2*(i % 2))*radial(a+i*h) for i in range(1, 512))))
            self.assertAlmostEqual(slab.integral(left, right, source), fsum(terms), delta=2.e-11)

    def test_periodic(self):
        ref = slab.integral(.25, .375, .22)
        self.assertLess(ref, 0.)
        self.assertAlmostEqual(ref, slab.integral(0., .125, .97), places=14)
        self.assertAlmostEqual(ref, -slab.integral(.875, 1., .03), places=14)
        self.assertAlmostEqual(slab.integral(0., 1., .02), 0., places=14)

    def test_budget(self):
        for n in (8, 16):
            gas = [.16/n]*n
            dark = [.84/n]*n
            x = [i/n for i in range(n)]
            g, d = slab.exchange(gas, dark, x)
            self.assertLess(max(map(abs, g+d)), 1.e-14)
            x[1] += .003
            gas[3] *= 2.
            g, d = slab.exchange(gas, dark, x)
            self.assertGreater(max(map(abs, g+d)), 1.e-5)
            self.assertLess(abs(fsum(a*m for a, m in zip(g+d, gas+dark))), 1.e-14)


if __name__ == "__main__":
    unittest.main()
