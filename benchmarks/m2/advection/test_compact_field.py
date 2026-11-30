"""Independent point, integral and periodic controls for the F02 endpoint reference."""

import json
import math
import unittest
from decimal import Decimal, localcontext
from fractions import Fraction as F

if __package__:
    from .compact_cell import reference, volume_target
    from .compact_field import box_energy, point
else:
    from compact_cell import reference, volume_target
    from compact_field import box_energy, point


AMP = F(1, 1000)
R = F(1, 5)
TUBE = F(3, 10)
HALF = F(1, 2)
FLOW = (F(1), HALF, -F(1, 4))
AXES = ("tube_x", "tube_y", "tube_z")
PI = Decimal(
    "3.141592653589793238462643383279502884197169399375105820974944592307816406286"
)
FACES = (
    (0, 4, 6, 2),
    (1, 3, 7, 5),
    (0, 1, 5, 4),
    (2, 6, 7, 3),
    (0, 2, 3, 1),
    (4, 5, 7, 6),
)


def coordinates(offset):
    return tuple(HALF + d for d in offset)


def corners(bounds):
    return [coordinates([bounds[j][(i >> j) & 1] for j in range(3)]) for i in range(8)]


def decimal(value):
    value = F(value)
    return Decimal(value.numerator) / Decimal(value.denominator)


def checked_intervals(test, intervals, expected, tolerance):
    for (left, right), exact in zip(intervals, expected):
        test.assertLessEqual(left, F(exact))
        test.assertLessEqual(F(exact), right)
        test.assertLessEqual(right - left, tolerance)


def mean_power(interval, exponent):
    a, b = interval
    return (b ** (exponent + 1) - a ** (exponent + 1)) / ((exponent + 1) * (b - a))


class CompactFieldTests(unittest.TestCase):
    def test_sphere_point_curl_and_support(self):
        position = coordinates((F(1, 16), -F(1, 32), F(1, 20)))
        step = F(1, 1 << 23)
        derivatives = []
        for i in range(3):
            plus, minus = list(position), list(position)
            plus[i] += step
            minus[i] -= step
            a = point(plus, 0, "sphere")["a"]
            b = point(minus, 0, "sphere")["a"]
            derivatives.append([(x - y) / float(2 * step) for x, y in zip(a, b)])
        measured = point(position, 0, "sphere")["b"]
        self.assertGreater(max(map(abs, measured)), 1e-3)
        for i, value in enumerate(measured):
            j, k = (i + 1) % 3, (i + 2) % 3
            self.assertAlmostEqual(
                value, derivatives[j][k] - derivatives[k][j], delta=4e-11
            )
        self.assertEqual(point(coordinates((0, 0, 0)), 0, "sphere")["b"], (0, 0, 0))
        for radius, region in ((R, "surface"), (R + step, "outside")):
            row = point(coordinates((0, radius, 0)), 0, "sphere")
            self.assertEqual(
                (row["region"], row["a"], row["b"]), (region, (0, 0, 0), (0, 0, 0))
            )

    def test_three_tube_curl_orientations_and_both_singular_sets(self):
        for axis, kind in enumerate(AXES):
            j, k = (axis + 1) % 3, (axis + 2) % 3
            for offset, region in (
                (0, "axis"),
                (TUBE / 2, "interior"),
                (TUBE, "surface"),
                (TUBE - F(1, 2**80), "interior"),
                (TUBE + F(1, 2**80), "outside"),
                (F(1, 2**1080), "interior"),
            ):
                d = [F(0)] * 3
                d[j] = offset
                row = point(coordinates(d), 0, kind)
                self.assertEqual(row["region"], region)
                if region in ("axis", "surface"):
                    self.assertIsNone(row["b"])
                else:
                    self.assertEqual(
                        row["b"],
                        tuple(
                            float(AMP) if i == k and region == "interior" else 0
                            for i in range(3)
                        ),
                    )
                expected = float(AMP * max(0, TUBE - offset))
                self.assertAlmostEqual(
                    row["a"][axis],
                    expected,
                    delta=max(2e-19 * expected, math.ulp(expected)),
                )
                if 0 < offset < TUBE:
                    self.assertGreater(row["a"][axis], 0)

    def test_point_transport_keeps_phase_across_periodic_seams(self):
        x = coordinates((F(3, 32), F(1, 16), -F(1, 32)))
        for t in (F(3, 4), F(1)):
            y = tuple(a + t * v + n for a, v, n in zip(x, FLOW, (2**48, -(2**54), 17)))
            for kind in ("sphere", *AXES):
                actual = point(y, t, kind)
                self.assertEqual(actual, point(x, 0, kind))
                self.assertGreater(max(map(abs, actual["b"])), 0)

    def test_sphere_cell_average_matches_independent_volume_polynomial(self):
        x, y, z = (F(1, 32), F(1, 16)), (-F(1, 32), F(1, 32)), (-F(1, 16), F(1, 16))
        result = volume_target(
            corners((x, y, z)), FACES, 0, "sphere", tolerance=F(1, 10**26)
        )
        weighted = F(0)
        for m in range(4):
            for i in range(m + 1):
                for j in range(m - i + 1):
                    k = m - i - j
                    coef = (
                        math.comb(3, m)
                        * (-1 / R**2) ** m
                        * math.comb(m, i)
                        * math.comb(m - i, j)
                    )
                    weighted += (
                        coef
                        * mean_power(x, 2 * i + 1)
                        * mean_power(y, 2 * j)
                        * mean_power(z, 2 * k)
                    )
        gx = -8 * AMP * weighted / R**2
        with localcontext() as ctx:
            ctx.prec = 85
            u = decimal(gx) / Decimal(14).sqrt()
            checked_intervals(
                self, result["cell_average_b"], (0, -3 * u, 2 * u), F(1, 10**26)
            )
        self.assertEqual(result["volume"], math.prod(b - a for a, b in (x, y, z)))
        self.assertEqual(result["centroid"], coordinates(((x[0] + x[1]) / 2, 0, 0)))

    def test_tube_cell_average_matches_integrated_radial_field(self):
        a, b, c = F(1, 16), F(1, 8), F(1, 32)
        tol = F(1, 10**7)
        result = volume_target(
            corners(((a, b), (-c, c), (-b, b))), FACES, 0, "tube_z", tolerance=tol
        )
        with localcontext() as ctx:
            ctx.prec = 85

            def primitive(x):
                u, v = decimal(x), decimal(c)
                h = (u * u + v * v).sqrt()
                return v * h + u * u * ((v + h) / u).ln()

            average = (
                decimal(AMP) * (primitive(b) - primitive(a)) / decimal((b - a) * 2 * c)
            )
            checked_intervals(self, result["cell_average_b"], (0, average, 0), tol)
        self.assertGreater(average, decimal(AMP) / 2)

    def test_edge_crossing_cell_contains_analytic_sphere_and_tube_fluxes(self):
        vertices = corners(((0, HALF), (-HALF, HALF), (-HALF, HALF)))
        tol = F(1, 10**6)
        with localcontext() as ctx:
            ctx.prec = 85
            g = -2 * PI * decimal(AMP * R**2 / 5) / Decimal(14).sqrt()
            for kind, values in (
                ("sphere", (0, -3 * g, 2 * g)),
                ("tube_z", (0, 2 * AMP * TUBE**2, 0)),
            ):
                result = volume_target(vertices, FACES, 0, kind, tolerance=tol)
                checked_intervals(self, result["cell_average_b"], values, tol)
                self.assertGreater(result["triangles_evaluated"], 4)

    def test_full_box_has_zero_average_b_in_both_profiles_and_all_tube_axes(self):
        v = corners(((-HALF, HALF),) * 3)
        for kind in ("sphere", *AXES):
            result = volume_target(v, FACES, 0, kind)
            self.assertEqual(result["volume"], 1)
            self.assertEqual(result["cell_average_b"], ((0, 0),) * 3)
            if kind in AXES:
                self.assertIsNone(result["point"]["b"])

    def test_skew_cell_remains_identical_in_translated_unwrapped_chart(self):
        scale = F(1, 32)
        vertices = [
            (x + (y - HALF) / 4, y, z)
            for x, y, z in corners(
                ((scale, 2 * scale), (-scale, scale), (-scale, scale))
            )
        ]
        t = F(3, 4)
        delta = tuple(v * t + n for v, n in zip(FLOW, (11, -5, 2)))
        translated = [tuple(x + d for x, d in zip(v, delta)) for v in vertices]
        for kind in ("sphere", "tube_y"):
            a = volume_target(vertices, FACES, 0, kind)
            b = volume_target(translated, FACES, t, kind)
            for field in ("volume", "point", "cell_average_b", "triangles_evaluated"):
                self.assertEqual(a[field], b[field])
            self.assertEqual(
                b["centroid"], tuple(x + d for x, d in zip(a["centroid"], delta))
            )

    def test_continuum_box_energy_matches_radial_integration(self):
        with localcontext() as ctx:
            ctx.prec = 85
            radial = F(1, 5)
            for k in range(1, 7):
                radial *= F(2 * k, 5 + 2 * k)
            for kind in ("sphere", *AXES):
                expected = (
                    decimal(F(256, 3) * AMP**2 * R * radial) * PI
                    if kind == "sphere"
                    else decimal(AMP**2 * TUBE**2) * PI / 2
                )
                lo, hi = box_energy(kind)
                self.assertLess(0, lo)
                checked_intervals(self, [(lo, hi)], [expected], F(1, 10**35))

    def test_snapshot_roundtrip_preserves_masks_bounds_and_persistent_ids(self):
        outside = (F(3, 8), F(7, 16))
        v = corners((outside,) * 3)
        cells = [
            {
                "id": key,
                "vertices": [list(map(str, p)) for p in v],
                "outward_faces": FACES,
            }
            for key in ("gas-22", "gas-11")
        ]
        request = {
            "schema": "openmhd-f02-cells-v1",
            "time": "0",
            "field": "sphere",
            "cells": cells,
        }
        reply = json.loads(json.dumps(reference(request), allow_nan=False))
        self.assertEqual(reply["schema"], "openmhd-f02-volume-reference-v1")
        self.assertEqual([cell["id"] for cell in reply["cells"]], ["gas-22", "gas-11"])
        self.assertEqual(reply["cells"][0]["cell_average_b"], [["0", "0"]] * 3)
        self.assertEqual(reply["cells"][0]["centroid_point"]["region"], "outside")
        for bad in ([], [cells[0], cells[0]], [dict(cells[0], id="")]):
            with self.assertRaises(ValueError):
                reference(dict(request, cells=bad))

    def test_inward_open_oversized_and_underresolved_cells_are_rejected(self):
        v = corners(((0, HALF), (-HALF, HALF), (-HALF, HALF)))
        with self.assertRaises(ValueError):
            volume_target(v, FACES[1:], 0, "sphere")
        with self.assertRaises(ValueError):
            volume_target(v, [FACES[0][::-1], *FACES[1:]], 0, "sphere")
        with self.assertRaises(ValueError):
            volume_target(corners(((-1, 1),) * 3), FACES, 0, "sphere")
        with self.assertRaisesRegex(RuntimeError, "triangle budget"):
            volume_target(v, FACES, 0, "sphere", max_triangles=2)
        for t, kind in ((F(-1, 16), "sphere"), (2, "tube_z"), (0, "unknown")):
            with self.assertRaises(ValueError):
                volume_target(v, FACES, t, kind)
