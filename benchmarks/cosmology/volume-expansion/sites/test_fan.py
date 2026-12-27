"""Analytic controls for the product-cell fan. Only the stdlib is required."""
import math
import unittest

import fan


def boxes(planes=(1/6, 1/2, 5/6)):
    rows = []
    for i in range(27):
        j = i % 3
        lo = (planes[j] + planes[j-1] - (j == 0))/2
        hi = (planes[j] + planes[(j+1) % 3] + (j == 2))/2
        y, z = (i//3 % 3 + .5)/3, (i//9 + .5)/3
        rows.append(dict(id=i, x=planes[j], y=y, z=z, cx=(lo+hi)/2, cy=y, cz=z,
                         mass=1.+i, width=hi-lo, volume=(hi-lo)/9))
    return rows


class Fan(unittest.TestCase):
    def test_octasection(self):
        for level in range(3):
            q = fan.rule(level)
            self.assertEqual(len(q), 4*8**level)
            for x in q:
                self.assertGreater(min(x), 0.)
                self.assertAlmostEqual(sum(x), 1., delta=1e-14)
            for k in range(4):
                for j in range(4):
                    moment = math.fsum(x[k]*x[j] for x in q)/len(q)
                    self.assertAlmostEqual(moment, (1+(k == j))/20, delta=1e-14)
        # Centroids of the four central children share the AB--CD diagonal.
        ring = ((0, 2), (0, 3), (1, 3), (1, 2))
        for child in range(4):
            vertices = ((0, 1), (2, 3), ring[child], ring[(child+1) % 4])
            start = 16+4*child
            for k in range(4):
                expected = sum(k in edge for edge in vertices)/8
                self.assertAlmostEqual(sum(x[k] for x in fan.rule(1)[start:start+4])/4,
                                       expected, delta=1e-14)

    def test_centroid_moments(self):
        gas = boxes((.08, .42, .91))
        for level in range(3):
            sites = list(fan.sites(gas, level, 0))
            self.assertEqual(len(sites), 24*4*8**level)
            self.assertAlmostEqual(math.fsum(w for _, w in sites), 1., delta=1e-14)
            for k, width in enumerate((gas[0]["width"], 1/3, 1/3)):
                self.assertAlmostEqual(math.fsum(w*x[k] for x, w in sites), 0., delta=1e-14)
                for j in range(3):
                    self.assertAlmostEqual(math.fsum(w*x[k]*x[j] for x, w in sites),
                                           width**2/12 if j == k else 0., delta=1e-14)

    def test_translation(self):
        first = boxes()
        moved = boxes((1/4, 7/12, 11/12))
        n = 12
        before = fan.assignments(first, first, 0, False, n, numpy=False)
        after = fan.assignments(moved, first, 0, True, n, numpy=False)
        for (_, a), (_, b) in zip(before, after):
            shifted = {(k+n*n) % n**3: v for k, v in a.items()}
            for k in shifted.keys() | b.keys():
                self.assertAlmostEqual(shifted.get(k, 0.), b.get(k, 0.), delta=1e-14)

    def test_changing_width(self):
        original = boxes()
        gas = boxes((1/8, 1/2, 7/8))
        gas[1]["mass"] *= 2
        def rows(current, held):
            return fan.assignments(current, original, 0, held, 12, numpy=False)
        initial = rows(original, False)
        retained, fresh = rows(gas, True), rows(gas, False)
        self.assertEqual(retained[1][0], 4.)
        self.assertEqual(fresh[1][0], 4.)
        # The middle centroid is stationary while the cell broadens.
        old, rigid, new = initial[1][1], retained[1][1], fresh[1][1]
        def distance(a, b):
            return math.fsum(abs(a.get(j, 0.)-b.get(j, 0.)) for j in a.keys() | b.keys())

        self.assertLess(distance(old, rigid), 1e-13)
        self.assertGreater(distance(rigid, new), 1e-3)

    def test_deposit(self):
        gas = boxes((.08, .42, .91))
        # Compare the selected backend against a Cartesian hat evaluated
        # at every grid node, independently of the eight-corner scatter.
        n = 5
        row = fan.assignments(gas, gas, 0, False, n)[0][1]
        center = [gas[0][k] for k in ("cx", "cy", "cz")]
        points = list(fan.sites(gas, 0, 0))
        for j in range(n**3):
            node = (j//n**2, j//n % n, j % n)
            def hat(x):
                return math.prod(max(0., 1-abs(math.remainder((u+v)*n-k, n)))
                                 for u, v, k in zip(center, x, node))
            value = math.fsum(w*hat(x) for x, w in points)
            self.assertAlmostEqual(row.get(j, 0.), value, delta=1e-14)

    def test_invalid_inputs(self):
        gas = boxes()
        for level in (-1, 3):
            with self.assertRaises(ValueError):
                fan.assignments(gas, gas, level, False, 8, numpy=False)
        for key, value in (("x", .2), ("mass", 0.), ("volume", 1.), ("id", 1)):
            damaged = boxes()
            damaged[3][key] = value
            with self.assertRaises(ValueError):
                fan.assignments(gas, damaged, 0, True, 8, numpy=False)


if __name__ == "__main__":
    unittest.main()
