"""Verify the anchored fit without using the analytic field to set a coefficient."""

from collections import defaultdict
from fractions import Fraction
from itertools import product
import json
import math
from pathlib import Path
import unittest

import centroid as c
from oblique_wave import GUIDE, point
from opening_factors import factor as f


def derivative_rows(owner):
    rows = []
    for axis in f.AXES:
        row = defaultdict(Fraction)
        for r, value in c.paired(owner, axis).items():
            row[r] += value
            row[tuple(x - (j == axis) for j, x in enumerate(r))] -= value
        rows.append(row)
    return rows


class CentroidControl(unittest.TestCase):
    def test_exact_derivative_and_divergence_rows(self):
        alpha, free, constrained = c.owner_rows()
        self.assertGreaterEqual(alpha, Fraction(7, 12))
        original = derivative_rows(free)
        changed = derivative_rows(constrained)
        for j, row in enumerate(changed):
            self.assertEqual(sum(row.values()), 0)
            for r, v in row.items():
                self.assertEqual(row.get(tuple(-x for x in r), 0), -v)
            moments = tuple(f.dot(row.values(), col) for col in zip(*(c.basis(r) for r in row)))
            self.assertEqual(moments, tuple(int(k == j + 1) for k in range(10)))
        # Every coefficient of D_central . (curl_constrained - curl_original)
        # vanishes, before periodic folding and for all three input components.
        for k in f.AXES:
            composed = defaultdict(Fraction)
            for j, axis, sign in ((k-2, k-1, 1), (k-1, k-2, -1)):
                for r, value in changed[axis].items():
                    for side in (-1, 1):
                        key = tuple(x + side * (i == j % 3) for i, x in enumerate(r))
                        composed[key] += sign * side * (value - original[axis][r]) / 2
            self.assertFalse(any(composed.values()))

    def test_all_shared_faces(self):
        # Apply the rational face rows to 512 actual centroid samples in
        # physical space, without the analytic mode or intercept simplification.
        alpha, _, constrained = c.owner_rows()
        _, _, prediction = c.symbol(alpha)
        n = c.N
        cells = list(product(range(n), repeat=3))
        samples, field = {}, {}
        for i in cells:
            x = tuple((k + 0.5)/n for k in i)
            samples[i] = point(x, 0., 0)["potential"]
            self.assertEqual(samples[i], point(x, 0., 1)["potential"])
            field[i] = list(GUIDE)

        for j in f.AXES:
            normal = tuple(int(k == j) for k in f.AXES)
            weights = [(r, float(w)) for r, w in c.paired(constrained, j).items()]
            for i in cells:
                def shift(r):
                    return tuple((a + b) % n for a, b in zip(i, r))

                peer = shift(normal)
                data = [(samples[shift(r)], w) for r, w in weights]
                trace = tuple(math.fsum(a[k] * w for a, w in data) for k in f.AXES)
                for k, v in enumerate(f.cross(normal, trace)):
                    field[i][k] += n * v
                    field[peer][k] -= n * v

        for i, b in field.items():
            phase = (f.dot(f.K, i) + sum(f.K)//2) % n
            self.assertLessEqual(math.dist(b, prediction[phase]), f.LIMIT)

    def test_signed_and_gas_checks(self):
        row = c.report()
        self.assertEqual(len(row["gas"]), 6)
        for name in ("cell_ls", "face_mean"):
            self.assertLessEqual(max(map(abs, row["signed_delta"][name])), f.LIMIT)
        self.assertTrue(row["fixed_cap_excludes_compact"])
        self.assertFalse(row["lower_than_both"])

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

        compare(json.loads(Path(__file__).with_name("result.json").read_bytes()), c.report())


if __name__ == "__main__":
    unittest.main()
