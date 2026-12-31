"""Analytic and direct controls for the force difference."""
from itertools import combinations
from math import dist, sin, tau
import unittest

import opening as f


class Opening(unittest.TestCase):
    def test_quadrature(self):
        self.assertAlmostEqual(f.shell(0, 1), 1., places=14)
        self.assertAlmostEqual(f.shell(0, .5), 19/30, places=14)
        # Inside 1/4 there is 263/1920. Outside 3/4 there is 77/1920.
        self.assertAlmostEqual(f.shell(.25, .75), 79/96, places=14)
        self.assertEqual(f.radial(f.LARGE), 0.)
        # Inner enclosed mass is 32 (q³/3 - 6q⁵/5 + q⁶).
        r = f.LARGE/8
        def m(q):
            return 32*(q**3/3-6*q**5/5+q**6)
        self.assertAlmostEqual(f.radial(r)*r**3, m(.25)-m(.125), places=14)

    def test_periodic(self):
        points = [(.99, .01, .98), (.03, .97, .03), (.5, .5, .5)]
        (i, j, dr, r), = f.pairs(points)
        self.assertEqual((i, j), (1, 0))
        self.assertLess(dist(dr, (-.04, .04, -.05)), 1.e-15)
        self.assertAlmostEqual(r*r, .0057, places=14)

    def test_symmetry(self):
        bodies = [(.1, .2, .3), (.1+f.SMALL, .2, .3)]
        parts, counts = f.scatter(bodies, [2., 3.], ["gas", "dm"])
        self.assertEqual(counts, {"dm-gas": 1})
        self.assertEqual(parts["gas"][0], [0.]*3)
        self.assertEqual(parts["dm"][1], [0.]*3)
        a = parts["dm"][0][0]
        self.assertAlmostEqual(a*f.SMALL**2, 3.*11/30, places=13)
        self.assertAlmostEqual(2*a, -3*parts["gas"][1][0], places=11)

    def test_search(self):
        pos = [tuple((a*i % 101)/101 for a in (13, 51, 7)) for i in range(101)]
        pos.extend([pos[0], (0., .999, .999)])
        def distance(u, v):
            return sum(min(abs(x-y), 1.-abs(x-y))**2 for x, y in zip(u, v))**.5
        wanted = {(j, i) for i, j in combinations(range(len(pos)), 2)
                  if distance(pos[i], pos[j]) < f.LARGE}
        got = [(i, j) for i, j, _, _ in f.pairs(pos)]
        self.assertGreater(len(wanted), 50)
        self.assertEqual(len(set(got)), len(got))
        self.assertEqual(set(got), wanted)
        self.assertEqual(f.scatter([pos[0]]*2, [1., 1.], ["gas"]*2)[0]["gas"], [[0.]*3]*2)

    def test_mode(self):
        for offset in (0., .5):
            xs = [(i+offset)/8 for i in range(8)]
            self.assertAlmostEqual(f.mode(xs, [-.001*sin(tau*x)/tau for x in xs]), 1., places=14)
            self.assertAlmostEqual(f.mode(xs, [.001]*len(xs)), 0., places=13)


if __name__ == "__main__":
    unittest.main()
