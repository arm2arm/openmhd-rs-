"""Cross-check integer hull decisions with a direct rational construction."""
from fractions import Fraction as Q
from itertools import product
from math import lcm
from random import Random
import unittest

import galaxy_geometry3_general_reference as reference


def rational(indices, vertices, normal):
    """Original rational monotone-chain and 3-D dot product, for comparison."""
    axis = max(range(3), key=lambda k: abs(normal[k]))
    x, y = [k for k in range(3) if k != axis]
    order = sorted(set(indices), key=lambda i: (vertices[i][x], vertices[i][y]))

    def half(sequence):
        result = []
        for i in sequence:
            while len(result) > 1:
                a, b, c = vertices[result[-2]], vertices[result[-1]], vertices[i]
                if (b[x]-a[x])*(c[y]-a[y]) > (b[y]-a[y])*(c[x]-a[x]):
                    break
                result.pop()
            result.append(i)
        return result[:-1]

    loop = half(order) + half(reversed(order))
    if len(loop) < 3:
        return []
    a, b, c = [vertices[k] for k in loop[:3]]
    if reference.dot(reference.cross(reference.sub(b, a), reference.sub(c, a)), normal) < 0:
        loop.reverse()
    return loop


class ExactPolygons(unittest.TestCase):
    def compare(self, vertices, normal):
        lifted = []
        for i, point in enumerate(vertices):
            d = (i+3)*lcm(*(v.denominator for v in point))
            lifted.append((tuple(int(v*d) for v in point), d))
        indices = list(range(len(vertices)))[::-1] + [0, 0]
        expected = rational(indices, vertices, normal)
        self.assertEqual(reference.polygon(indices, vertices, normal), expected)
        self.assertEqual(reference.polygon(indices, vertices, normal, lifted), expected)
        return expected

    def test_sub_ulp_turns_signed_axes_and_duplicates(self):
        tiny = Q(1, 2**130)
        self.assertEqual(float(1+tiny), 1.)
        for k, sign in product(range(3), (-1, 1)):
            normal = tuple(sign if i == k else 0 for i in range(3))
            vertices = []
            for x, y in ((0, 0), (1, 0), (1+tiny, Q(1, 2)), (1, 1), (0, 1), (0, Q(1, 2))):
                p = [x, y]
                p.insert(k, Q(-7, 11))
                vertices.append(tuple(p))
            self.assertEqual(len(self.compare(vertices, normal)), 5)

    def test_collinear_and_empty_faces(self):
        for n in range(6):
            vertices = [(i, Q(i, 3), 0) for i in range(n)]
            ids = list(range(n))
            self.assertEqual(reference.polygon(ids, vertices, (0, 0, 1)), [])
            if n:
                self.assertEqual(self.compare(vertices, (0, 0, 1)), [])

    def test_skew_normals_different_denominators(self):
        rng = Random(260935989)
        for normal in ((-3, 5, 1), (8, 2, -7), (1, -3, 5), (1, 1, -1)):
            for _ in range(16):
                vertices = []
                for _ in range(14):
                    x, y = (Q(rng.randrange(-999, 999), rng.getrandbits(110)+1) for _ in range(2))
                    z = (Q(2, 9)-normal[0]*x-normal[1]*y)/normal[2]
                    vertices.append((x, y, z))
                self.compare(vertices, normal)

    def test_exact_cube_and_refused_bad_scale(self):
        planes = [dict(n=tuple(sign if k == axis else 0 for k in range(3)), h=1)
                  for axis in range(3) for sign in (-1, 1)]
        vertices, faces, cert = reference.certified_surface(planes, 7, reference.exact_vertices(planes))
        self.assertEqual((cert["vertices"], cert["edges"], cert["faces"]), (8, 12, 6))
        for plane, loop in faces:
            self.assertEqual(loop, rational(loop, vertices, plane["n"]))
        with self.assertRaises(ValueError):
            reference.certified_surface(planes, 1, [(((1, 1, 1), -1), [1, 3, 5])])


if __name__ == "__main__":
    unittest.main()
