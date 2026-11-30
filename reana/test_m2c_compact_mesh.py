"""Independent integration, chart and orientation checks for the F02 mesh sampler."""

import math
import unittest
from fractions import Fraction as F

import numpy as np
from compact_cell import quadratic_moments
from compact_field import AMPLITUDE, SPHERE_RADIUS, TUBE_RADIUS
from m2b_periodic_geometry import cartesian, generators, irregular
from m2c_compact_mesh import cartesian_fans, cell_fields, integrate_faces
from m2c_compact_mesh_check import compare_cells
from m2c_compact_quadrature import NODES, WEIGHTS, triangle_means

ORIGIN = np.full(3, 0.5)
FLOW = np.array([1.0, 0.5, -0.25])


def line_integral(start, image, radius):
    """Integral of 2(1-u) [R-|start+u-image|]+ for 0<=u<=1."""
    knots = sorted(
        {F(0), F(1)}
        | {x for x in (image - radius - start, image - start, image + radius - start) if 0 < x < 1}
    )
    total = F(0)
    for a, b in zip(knots, knots[1:]):
        mid = start + (a + b) / 2 - image
        if abs(mid) < radius:
            sign = 1 if mid >= 0 else -1
            c = radius - sign * (start - image)
            total += 2 * c * (b - a) - (c + sign) * (b * b - a * a) + F(2, 3) * sign * (b**3 - a**3)
    return AMPLITUDE * total


class CompactMeshTests(unittest.TestCase):
    def test_disjoint_rational_endpoint_or_wrong_cell_id_is_rejected(self):
        faces = ((0, 4, 6, 2), (1, 3, 7, 5), (0, 1, 5, 4), (2, 6, 7, 3), (0, 2, 3, 1), (4, 5, 7, 6))
        cell = dict(
            id="outer",
            vertices=[[str(F((i >> k) & 1, 16)) for k in range(3)] for i in range(8)],
            outward_faces=faces,
        )
        snapshot = dict(
            schema="openmhd-f02-cells-v1",
            field="sphere",
            time="0",
            absolute_width="1/10000000",
            cells=[cell],
        )
        row = dict(id="outer", volume="1/4096", cell_average_b=[["0", "0"]] * 3)
        ref = dict(snapshot, schema="openmhd-f02-volume-reference-v1", cells=[row])
        self.assertEqual(compare_cells(snapshot, ref)["cells"][0]["triangle_evaluations"], 0)
        row["cell_average_b"][0] = ["1/100", "1/100"]
        with self.assertRaisesRegex(ArithmeticError, "disjoint"):
            compare_cells(snapshot, ref)
        row["id"] = "different"
        with self.assertRaisesRegex(ValueError, "identities"):
            compare_cells(snapshot, ref)

    def test_duffy_rule_integrates_all_barycentric_moments_through_eight(self):
        self.assertLess(np.sum(abs(WEIGHTS)), 3)
        self.assertTrue(np.array_equal(NODES.sum(axis=1), np.ones(len(NODES))))
        for i in range(9):
            for j in range(9 - i):
                exact = F(2 * math.factorial(i) * math.factorial(j), math.factorial(i + j + 2))
                value = WEIGHTS @ (NODES[:, 1] ** i * NODES[:, 2] ** j)
                self.assertLessEqual(abs(value - float(exact)), 2e-15)

    def test_sphere_inside_agrees_with_rational_moments_and_exterior_is_zero(self):
        offsets = [[F(i, 32) for i in row] for row in ((1, 0, 2), (0, -1, 1), (-2, 1, 0))]
        exact = AMPLITUDE * quadratic_moments(offsets, 1, -1 / SPHERE_RADIUS**2, 4)[-1]
        vertices = ORIGIN + np.asarray(offsets, dtype=float)
        exterior = vertices + np.array([0.375, 0, 0])
        lo, hi, cost = triangle_means([vertices, exterior], "sphere", ORIGIN, 1e-10)
        self.assertLessEqual(F.from_float(float(lo[0])), exact)
        self.assertLessEqual(exact, F.from_float(float(hi[0])))
        self.assertLessEqual(hi[0] - lo[0], 1e-10)
        self.assertEqual((lo[1], hi[1], cost[1]), (0, 0, 0))
        self.assertEqual(cost[0], 1)

    def test_axial_fan_with_rank_one_projection_integrates_through_tube_edge(self):
        a = F(1, 2)
        exact = AMPLITUDE * (TUBE_RADIUS**2 / a - TUBE_RADIUS**3 / (3 * a * a))
        for axis, kind in enumerate(("tube_x", "tube_y", "tube_z")):
            tri = np.broadcast_to(ORIGIN, (3, 3)).copy()
            tri[1, (axis + 1) % 3] += float(a)
            tri[2, axis] += 0.125
            lo, hi, cost = triangle_means([tri], kind, ORIGIN, 3e-9)
            self.assertLessEqual(lo[0], float(exact))
            self.assertLessEqual(float(exact), hi[0])
            self.assertLessEqual(hi[0] - lo[0], 3e-9)
            self.assertGreater(cost[0], 1)

    def test_periodic_face_mean_includes_both_intersecting_tube_images(self):
        start = F(5, 8)
        left = line_integral(start, F(1, 2), TUBE_RADIUS)
        right = line_integral(start, F(3, 2), TUBE_RADIUS)
        self.assertGreater(min(left, right), F(1, 10**8))
        tri = np.array([[0.625, 0.5, 0.5], [1.625, 0.5, 0.5], [0.625, 0.5, 0.625]])
        lo, hi, _ = triangle_means([tri], "tube_z", ORIGIN, 3e-9)
        self.assertLessEqual(lo[0], float(left + right))
        self.assertLessEqual(float(left + right), hi[0])
        self.assertGreater(lo[0], float(max(left, right)))
        self.assertLessEqual(hi[0] - lo[0], 3e-9)

    def test_sphere_octant_flux_matches_the_independent_quarter_disk_integral(self):
        n = 4
        mesh = cartesian(n, generators(n, False))
        lo, hi, stats = cell_fields(n, mesh, True, "sphere", 0)
        # Three inner faces of the positive octant intercept quarter disks. The
        # far faces are exterior. Each disk integral is pi R^2 A0 / 20.
        index = np.ravel_multi_index((2, 2, 2), (n, n, n))
        factor = math.pi * float(SPHERE_RADIUS**2 * AMPLITUDE) * n**3 / 20
        exact = -factor * np.cross(np.ones(3), np.array([1, 2, 3]) / math.sqrt(14))
        self.assertTrue(np.all((lo[index] <= exact) & (exact <= hi[index])))
        self.assertLessEqual(stats["maximum_component_width"], 1e-7)
        self.assertTrue(np.all(lo.sum(axis=0) <= 0) and np.all(hi.sum(axis=0) >= 0))
        self.assertEqual(stats["triangles"], 12 * n**3)

    def test_jittered_mesh_preserves_the_translated_tube_and_box_mean(self):
        n = 4
        mesh = irregular(n, generators(n, True))
        lo, hi, stats = cell_fields(n, mesh, False, "tube_x", 0)
        lo1, hi1, final = cell_fields(n, mesh, False, "tube_x", 1, FLOW)
        self.assertTrue(np.array_equal(lo, lo1) and np.array_equal(hi, hi1))
        self.assertEqual(stats, final)
        self.assertGreater(stats["triangle_evaluations"], 0)
        self.assertLessEqual(stats["maximum_component_width"], 1e-7)
        self.assertTrue(np.all(mesh["vol"] @ lo <= 0) and np.all(mesh["vol"] @ hi >= 0))
        self.assertTrue(np.any(lo[:, 1:] > 1e-5))

    def test_face_verification_rejects_reversed_orientation_and_missing_inventory(self):
        n = 3
        mesh = cartesian(n, generators(n, False))
        ix, d, _ = next(cartesian_fans(n, mesh))
        reverse = d[:, ::-1, :]
        with self.assertRaisesRegex(ValueError, "orientation"):
            integrate_faces(
                mesh,
                [(ix, reverse, np.roll(reverse, -1, axis=1))],
                "sphere",
                0,
                (0, 0, 0),
                1e-7,
                1000,
            )
        with self.assertRaisesRegex(ValueError, "incomplete faces"):
            integrate_faces(mesh, [], "sphere", 0, (0, 0, 0), 1e-7, 1000)

    def test_invalid_charts_tolerances_and_subdivision_budget_raise(self):
        tri = np.array([[0.5, 0.5, 0.5], [1, 0.5, 0.5], [0.5, 0.5, 0.625]])
        with self.assertRaisesRegex(ArithmeticError, "budget exhausted"):
            triangle_means([tri], "tube_z", ORIGIN, 1e-10, budget=1)
        for width in (0, -1, float("nan")):
            with self.assertRaisesRegex(ValueError, "width"):
                triangle_means([tri], "tube_z", ORIGIN, width)
        with self.assertRaisesRegex(ValueError, "chart"):
            triangle_means([tri + 10], "sphere", ORIGIN, 1e-7)
