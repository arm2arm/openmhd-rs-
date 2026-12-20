"""Independent polynomial and real-space controls for the opening factorization."""

from itertools import product
import json
import math
from pathlib import Path
import unittest

import factor as f
from oblique_wave import AMPLITUDE, GUIDE, point


class Opening(unittest.TestCase):
    def test_quadratic_columns(self):
        def basis(r):
            x, y, z = r
            return (1, x, y, z, x*x, y*y, z*z, x*y, x*z, y*z)

        for column in range(10):
            jet = f.fit(lambda r: basis(r)[column])
            result = (jet.value, *jet.gradient, *jet.diagonal, *jet.mixed)
            for i, x in enumerate(result):
                self.assertLessEqual(abs(x - int(i == column)), f.LIMIT)
            for j, sign in product(f.AXES, (-1, 1)):
                expected = (1, *(sign / 2 if k == j else 0 for k in f.AXES),
                            *(1/4 if k == j else 1/12 for k in f.AXES), 0, 0, 0)
                self.assertLessEqual(abs(f.owner(jet, j, sign) - expected[column]), f.LIMIT)

    def test_all_periodic_faces(self):
        # Direct centroid samples, real fits and a paired scatter with each face
        # visited once. No Fourier phase reduction or shared symbol in the sum.
        n = f.N
        cells = list(product(range(n), repeat=3))
        samples, point_b = {}, {}
        for i in cells:
            x = tuple((k + 0.5) / n for k in i)
            wave = point(x, 0., 0)
            samples[i] = wave["potential"]
            self.assertEqual(samples[i], point(x, 0., 1)["potential"])
            point_b[i] = f.minus(wave["magnetic"], GUIDE)

        def shift(i, r):
            return tuple((a + b) % n for a, b in zip(i, r))

        jets = {i: [f.fit(lambda r: samples[shift(i, r)][k]) for k in f.AXES] for i in cells}
        field = {i: [0., 0., 0.] for i in cells}
        for i, j in product(cells, f.AXES):
            normal = tuple(int(k == j) for k in f.AXES)
            peer = shift(i, normal)
            trace = [(f.owner(a, j, 1).real + f.owner(b, j, -1).real) / 2
                     for a, b in zip(jets[i], jets[peer])]
            for k, v in enumerate(f.cross(normal, trace)):
                field[i][k] += n * v
                field[peer][k] -= n * v

        result = f.report()["factors"]
        losses = []
        for i in cells:
            target = tuple(b * math.prod(f.SINC) for b in point_b[i])
            losses.append(math.dist(field[i], target) / AMPLITUDE)
            phase = f.PHASES[(f.dot(f.K, i) + sum(f.K)//2) % n]
            expected = f.cross(tuple(1j * x for x in result["derivative"]), f.POTENTIAL)
            self.assertLessEqual(math.dist(field[i], [AMPLITUDE * x for x in f.physical(phase, expected)]),
                                 f.LIMIT)
        for k in f.AXES:
            self.assertLessEqual(abs(math.fsum(v[k] for v in field.values())), f.LIMIT)
        self.assertAlmostEqual(math.fsum(losses) / len(cells), result["magnetic_error"]["original"],
                               delta=f.LIMIT)

    def test_opposite_terms_cancel(self):
        parts = {"larger": tuple(2 * v for v in f.POINT), "opposite": tuple(-v for v in f.POINT)}
        rows = f.decompose(f.POINT, parts)["terms"]
        self.assertAlmostEqual(rows["larger"]["share"], 2, delta=f.LIMIT)
        self.assertAlmostEqual(rows["opposite"]["share"], -1, delta=f.LIMIT)
        self.assertAlmostEqual(rows["opposite"]["L1"], 1, delta=f.LIMIT)
        with self.assertRaisesRegex(ValueError, "closure"):
            f.decompose(f.TARGET, parts)

    def test_digest_required(self):
        with self.assertRaisesRegex(ValueError, "digest"):
            f.pinned(next(iter(f.PINS)), "0" * 64)

    def test_archive(self):
        def compare(saved, current):
            if isinstance(saved, (int, float)):
                self.assertAlmostEqual(saved, current, delta=f.LIMIT)
            elif isinstance(saved, dict):
                self.assertEqual(saved.keys(), current.keys())
                for key in saved:
                    compare(saved[key], current[key])
            elif isinstance(saved, list):
                self.assertEqual(len(saved), len(current))
                for a, b in zip(saved, current):
                    compare(a, b)
            else:
                self.assertEqual(saved, current)

        compare(json.loads(Path(__file__).with_name("result.json").read_bytes()), f.report())


if __name__ == "__main__":
    unittest.main()
