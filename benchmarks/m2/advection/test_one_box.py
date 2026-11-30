import math
import unittest
from decimal import Decimal, localcontext
from fractions import Fraction as F

if __package__:
    from .one_box import FLOW, MEANS, point, reference, volume_target
    from .reference_case import BOX_FACES, HALF, SITE, chart
else:
    from one_box import FLOW, MEANS, point, reference, volume_target
    from reference_case import BOX_FACES, HALF, SITE, chart


ZERO = MEANS["zero"]
IMPOSED = MEANS["imposed"]
PI = Decimal("3.141592653589793238462643383279502884197169399375105820974944592307816406286")


def decimal(x):
    x = F(x)
    return Decimal(x.numerator) / Decimal(x.denominator)


def trig(turns, sine):
    x = 2 * PI * decimal((F(turns) + F(1, 2)) % 1 - F(1, 2))
    term = x if sine else Decimal(1)
    total, n = term, int(sine)
    while term:
        term *= -x * x / ((n + 1) * (n + 2))
        total += term
        if abs(term) < Decimal("1e-72"):
            break
        n += 2
    return total


def fields(x, t, mean):
    q = point(x, t, mean)
    return q["reduced_a"], q["b"]


def target(cell, t, mean=ZERO):
    return volume_target(cell["vertices"], cell["outward_faces"], t, mean)


class OneBoxReferenceTests(unittest.TestCase):
    def test_initial_full_vector_and_cyclic_curl_signs(self):
        a, b = fields((F(1, 4), 0, F(1, 2)), 0, IMPOSED)
        for raw in a:
            self.assertAlmostEqual(raw, 0)
        for raw, exact in zip(b, (math.tau * 2 + float(IMPOSED[0]), *map(float, IMPOSED[1:]))):
            self.assertAlmostEqual(raw, exact)

    def test_point_curl_and_divergence_from_independent_differences(self):
        x = (F(5, 32), F(13, 32), F(7, 16))
        h, t = F(1, 1 << 18), F(3, 16)
        da, db = [], []
        for j in range(3):
            plus, minus = list(x), list(x)
            plus[j] += h
            minus[j] -= h
            ap, bp = fields(plus, t, IMPOSED)
            am, bm = fields(minus, t, IMPOSED)
            da.append([(p - m) / float(2 * h) for p, m in zip(ap, am)])
            db.append([(p - m) / float(2 * h) for p, m in zip(bp, bm)])
        self.assertLess(abs(sum(da[i][i] for i in range(3))), 1e-10)
        self.assertLess(abs(sum(db[i][i] for i in range(3))), 1e-8)
        for i, b in enumerate(fields(x, t, IMPOSED)[1]):
            j, k = (i + 1) % 3, (i + 2) % 3
            self.assertAlmostEqual(da[j][k] - da[k][j] + float(IMPOSED[i]), b, delta=2e-9)

    def test_one_box_endpoint_is_translated_in_all_three_directions(self):
        x = (F(15, 16), F(3, 16), F(1, 8))
        expected = fields((x[0], x[1] - F(1, 2), x[2] + F(1, 4)), 0, IMPOSED)
        self.assertEqual(fields(x, 1, IMPOSED), expected)
        self.assertGreater(max(abs(a-b) for a, b in zip(expected[1], fields(x, 0, IMPOSED)[1])), 1)

    def test_split_frame_changes_reduced_potential_and_uniform_offset(self):
        t = F(3, 4)
        lab = point(SITE, t, IMPOSED, ZERO)
        moving = point(SITE, t, IMPOSED, FLOW)
        # Explicit v cross B0, using the three stored binary64 mean components.
        bx, by, bz = IMPOSED
        exact = (bz/2 + by/4, -bx/4 - bz, by - bx/2)
        self.assertEqual(lab["b"], moving["b"])
        self.assertEqual(lab["uniform_k"], [0, 0, 0])
        for i in range(3):
            self.assertEqual(moving["uniform_k"][i], float(t * exact[i]))
            self.assertAlmostEqual(lab["reduced_a"][i], moving["reduced_a"][i] + float(t * exact[i]))

    def test_rigid_voronoi_crossing_preserves_cell_averages_and_point_a(self):
        a = target(chart("comoving", 0, "corner"), 0, IMPOSED)
        b = target(chart("comoving", 1, "corner"), 1, IMPOSED)
        for key in ("cell_average_reduced_a", "cell_average_b", "volume"):
            self.assertEqual(a[key], b[key], key)
        self.assertEqual(a["centroid_point"]["reduced_a"], b["centroid_point"]["reduced_a"])
        self.assertEqual(tuple(F(y)-F(x) for x, y in zip(a["centroid"], b["centroid"])), FLOW)

    def test_exact_intervals_contain_independent_box_sinc_products(self):
        t = F(1, 4)
        cell = chart("deforming", t, "box")
        q = target(cell, t, IMPOSED)
        vertices = [list(map(F, p)) for p in cell["vertices"]]
        with localcontext() as ctx:
            ctx.prec = 78
            s, c = [], []
            for i in range(3):
                lo, hi = min(p[i] for p in vertices), max(p[i] for p in vertices)
                width = hi - lo
                mid = (hi + lo) / 2 - t * FLOW[i]
                sinc = trig(width / 2, True) / (PI * decimal(width))
                s.append(trig(mid, True) * sinc)
                c.append(trig(mid, False) * sinc)
            for i in range(3):
                j, k = (i + 1) % 3, (i + 2) % 3
                for name, expected in (("cell_average_b", decimal(IMPOSED[i]) + 2*PI*s[i]*(c[j]-c[k])),
                                       ("cell_average_reduced_a", s[j]*s[k])):
                    lower, upper = map(F, q[name][i])
                    self.assertLessEqual(lower, F(expected))
                    self.assertLessEqual(F(expected), upper)
                    self.assertLess(upper-lower, F(1, 10**25))
        self.assertGreater(max(abs(q["centroid_point"]["b"][i] - float(F(row[0])))
                               for i, row in enumerate(q["cell_average_b"])), 1e-3)

    def test_diagonal_neighbor_bisects_clipped_face_and_exact_first_moment(self):
        for t in (F(0), F(1)):
            cell = chart("deforming", t, "corner")
            site = tuple(map(F, cell["site"]))
            far = tuple(map(F, cell["neighbors"][-1]))
            vertices = [tuple(map(F, p)) for p in cell["vertices"]]
            for p in vertices:
                owner_d = sum((u-v)**2 for u, v in zip(p, site))
                distances = [sum((u-F(v))**2 for u, v in zip(p, other)) for other in cell["neighbors"]]
                self.assertLessEqual(owner_d, min(distances))
            for index in cell["outward_faces"][-1]:
                p = vertices[index]
                self.assertEqual(sum((u-v)**2 for u,v in zip(p,site)), sum((u-v)**2 for u,v in zip(p,far)))
            d = 3*HALF - 3*(far[0]-site[0])/2
            cut, whole = d**3/6, (2*HALF)**3
            expected = tuple(v - cut*(HALF-d/4)/(whole-cut) for v in site)
            q = target(cell, t)
            self.assertEqual(F(q["volume"]), whole-cut)
            self.assertEqual(tuple(map(F, q["centroid"])), expected)
            self.assertNotEqual(expected, tuple(sum(p[i] for p in vertices)/len(vertices) for i in range(3)))

    def test_periodic_integer_chart_lift_preserves_phase_for_large_offsets(self):
        cell = chart("fixed", 0, "box")
        lift = (10**17, -5*10**16, 3)
        shifted = dict(cell, vertices=[[F(x)+n for x, n in zip(p, lift)] for p in cell["vertices"]])
        a, b = target(cell, 1), target(shifted, 1)
        for key in ("cell_average_b", "cell_average_reduced_a", "centroid_point"):
            self.assertEqual(a[key], b[key], key)

    def test_periodic_box_preserves_imposed_mean(self):
        verts = [tuple((i >> j) & 1 for j in range(3)) for i in range(8)]
        q = volume_target(verts, BOX_FACES, F(3, 8), IMPOSED)
        for row, expected in zip(q["cell_average_b"], IMPOSED):
            lo, hi = map(F, row)
            self.assertLessEqual(lo, expected)
            self.assertLessEqual(expected, hi)
            self.assertLess(hi-lo, F(1, 10**25))

    def test_rejects_reversed_or_open_owner_boundaries(self):
        cell = chart("fixed", 0, "box")
        with self.assertRaisesRegex(ValueError, "inward"):
            target(dict(cell, outward_faces=(BOX_FACES[0][::-1],) + BOX_FACES[1:]), 0)
        with self.assertRaisesRegex(ValueError, "open"):
            target(dict(cell, outward_faces=BOX_FACES[:-1]), 0)

    def test_endpoint_schema_rejects_duplicate_ids_and_out_of_campaign_time(self):
        cell = chart("fixed", 0, "box")
        packet = {"schema": "openmhd-f01-cells-v1", "time": "0", "mean": "imposed", "cells": [cell,cell]}
        with self.assertRaisesRegex(ValueError, "persistent IDs"):
            reference(packet)
        with self.assertRaisesRegex(ValueError, "between 0 and 1"):
            reference(dict(packet, time="3/2"))
        with self.assertRaisesRegex(ValueError, "schema"):
            reference(dict(packet, schema="obsolete"))
