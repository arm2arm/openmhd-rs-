"""Independent exact controls for prescribed-field rates and spatial absolute fluxes."""

import math
import unittest
from fractions import Fraction as F

from review_face_flux import check_polygon_area, gauss, quadrature
from s20_face_flux import lattice_triangles, sample, snapshots, spatial_bounds
from s20_flux_interval import CHANNELS, Arithmetic, Fields, Phase
from s20_reference import oracle, payload, word


def constant(**changes):
    values = {
        "gamma": 2,
        "p": 1,
        "rho0": 1,
        "rho_x": 0,
        "rho_y": 0,
        "rho_z": 0,
        "potential_amplitude": 0,
        "vx": 0,
        "vy": 0,
        "vz": 0,
        "bx": 0,
        "by": 0,
        "bz": 0,
        "phi": 0,
    }
    values.update(changes)
    return {k: word(v) for k, v in values.items()}


def rates(a, fields, x, t, d, e, w):
    vector = lambda vec: tuple(a.bounds(y) for y in vec)
    xx = vector(x)
    time = a.bounds(t)
    return fields.flux(
        xx, time, vector(d), vector(e), vector(w), fields.phases(xx, time)
    )


class SurfaceFluxTests(unittest.TestCase):
    def test_gaussian_rule_integrates_its_registered_polynomial_degrees(self):
        for order in (8, 12, 16):
            rule = gauss(order)
            self.assertEqual(len(rule), order)
            self.assertTrue(all(0 < x < 1 and w > 0 for x, w in rule))
            for power in (0, 1, 2, 2 * order - 1):
                value = math.fsum(weight * x**power for x, weight in rule)
                self.assertLess(abs(value - 1 / (power + 1)), 2e-14)

    def test_independent_surface_quadrature_includes_the_triangle_jacobian(self):
        check_polygon_area(2 / 3, ["2/3", "2/3"])
        edge = 1.0 + 32 * math.ulp(1.0)
        check_polygon_area(edge, ["7/7", "7/7"])
        with self.assertRaisesRegex(ValueError, "independent area"):
            check_polygon_area(math.nextafter(edge, math.inf), ["7/7", "7/7"])
        xyz = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)]

        def polynomial(point):
            x, y, _ = point
            return (1.0, x, y, x * x, x * y, y * y, x**3, y**3, x * x * y)

        expected = (1.0, 1 / 3, 1 / 3, 1 / 6, 1 / 12, 1 / 6, 1 / 10, 1 / 10, 1 / 30)
        for order in (8, 12, 16):
            signed, absolute = quadrature(xyz, polynomial, order)
            self.assertEqual(signed, absolute)
            self.assertLess(max(abs(x - y) for x, y in zip(signed, expected)), 2e-14)

    def test_directed_positive_and_negative_products_and_square_roots(self):
        a = Arithmetic(80)
        x = F(-2, 3)
        y = F(7, 11)
        lo, hi = a.fractions(a.mul(a.bounds(x), a.bounds(y)))
        self.assertLessEqual(lo, x * y)
        self.assertGreaterEqual(hi, x * y)
        lo, hi = a.fractions(a.fraction_sqrt(y))
        self.assertLessEqual(lo * lo, y)
        self.assertGreaterEqual(hi * hi, y)
        self.assertEqual(a.square(a.bounds(-2, 1)), a.bounds(0, 4))

    def test_transcendentals_resolve_independent_algebraic_values_at_all_precisions(
        self,
    ):
        for digits in (80, 160, 320):
            a = Arithmetic(digits)
            bound = F(1, 10**digits)
            for turns, negative in [(F(1, 12), False), (F(-1, 12) - 2**60, True)]:
                s, c = a.sincos(turns)
                lo, hi = a.fractions(s)
                value = F(-1 if negative else 1, 2)
                self.assertLessEqual(lo, value)
                self.assertGreaterEqual(hi, value)
                self.assertLess(hi - lo, bound)
                lo, hi = a.fractions(c)
                self.assertLessEqual(lo * lo, F(3, 4))
                self.assertGreaterEqual(hi * hi, F(3, 4))
                self.assertLess(hi - lo, bound)
            self.assertEqual(a.sincos(F(1, 4)), (a.one, a.zero))

    def test_translated_phase_box_encloses_both_sides_of_zero_and_a_stationary_extremum(
        self,
    ):
        a = Arithmetic(80)
        delta = F(1, 2**22)
        phase = Phase(a, a.bounds(0))
        window = a.bounds(-delta, delta)
        s, c = phase.evaluate(window)
        self.assertLess(s[0], 0)
        self.assertGreater(s[1], 0)
        self.assertEqual(c[1], a.unit)
        for q in (-delta, 0, delta):
            for full, point in zip((s, c), a.sincos(q)):
                self.assertTrue(full[0] <= point[0] <= point[1] <= full[1])

    def test_hydrodynamic_ale_flux_includes_pressure_work_and_moving_surface(self):
        a = Arithmetic(80)
        fields = Fields(a, constant(rho0=2, vx=F(1, 2)))
        actual = rates(
            a, fields, (F(1, 2), 0, 0), 0, (2, 0, 0), (1, 0, 0), (F(1, 4), 0, 0)
        )
        expected = (F(1, 8), F(7, 4), F(23, 8), 0, 0, F(67, 32), 0, 0, 0)
        self.assertEqual(actual, tuple(a.bounds(x) for x in expected))

    def test_magnetic_tension_energy_and_frame_completed_induction(self):
        a = Arithmetic(80)
        fields = Fields(a, constant(vx=F(1, 2), vy=F(1, 4), bx=1, by=2))
        actual = rates(a, fields, (0, 0, 0), 0, (1, 0, 0), (1, 0, 0), (0, 0, 0))
        expected = (0, F(1, 2), F(11, 4), F(-15, 8), 0, F(165, 64), F(1, 2), 1, 0)
        self.assertEqual(actual, tuple(a.bounds(x) for x in expected))

    def test_periodic_analytic_curl_sign_and_advected_phase(self):
        a = Arithmetic(80)
        fields = Fields(
            a,
            constant(vy=1, potential_amplitude=F(1, 8), rho_x=F(1, 8), rho_y=F(1, 16)),
        )

        def observed(y, t):
            return rates(
                a, fields, (F(1, 4), y, F(1, 2)), t, (0, 1, 0), (0, 1, 0), (0, 0, 0)
            )

        first = observed(0, 0)
        self.assertEqual(first, observed(F(1, 2), F(1, 2)))
        self.assertEqual(first[1], a.bounds(F(19, 16)))
        expected = a.divide_int(a.tau, 4)
        self.assertTrue(max(first[6][0], expected[0]) <= min(first[6][1], expected[1]))
        self.assertGreater(first[6][0], 0)
        self.assertEqual(first[7:], (a.zero, a.zero))

    def test_triangle_partition_signed_and_unsigned_cancellation_are_distinct(self):
        a = Arithmetic(80)
        vertices = [
            tuple(a.bounds(x) for x in p) for p in [(-1, 0, 0), (1, 0, 0), (1, 1, 0)]
        ]
        mean, norm = spatial_bounds(a, vertices, 32, lambda x: (x[0],) * len(CHANNELS))
        signed = a.fractions(mean[0])
        absolute = a.fractions(norm[0])
        self.assertTrue(signed[0] <= F(1, 3) <= signed[1])
        self.assertTrue(absolute[0] <= F(1, 2) <= absolute[1])
        self.assertLess(signed[1], absolute[0])
        self.assertEqual(len(set(lattice_triangles(16))), 256)

    def test_true_s20_triangle_with_constant_gas_has_coincident_centroid_and_surface_mass(
        self,
    ):
        literal = payload(16, 0, [0, 1, 2], True)
        literal["field_parameters"] = constant(rho0=2, vz=1)
        c = oracle(literal)
        a = Arithmetic(80)
        r = sample(a, literal, c["quantile_polygons"][1], (2, 4))
        mass = tuple(map(F, r["centroid_rate"]["mass"]))
        for level in r["levels"]:
            surface = tuple(map(F, level["signed_surface_rate"]["mass"]))
            self.assertLessEqual(max(mass[0], surface[0]), min(mass[1], surface[1]))
        self.assertGreater(mass[0], 0)
        self.assertEqual(r["event_fraction"], "1/2")

    def test_invalid_thermodynamics_precision_and_stale_geometry_rejected(self):
        a = Arithmetic(80)
        with self.assertRaises(ValueError):
            Arithmetic(60)
        with self.assertRaises(ValueError):
            Fields(a, constant(p=0))
        with self.assertRaises(ValueError):
            Fields(a, constant(rho_x=1))
        with self.assertRaises(ValueError):
            list(lattice_triangles(False))
        p = payload(28, 0, [0, 1, 2], True)
        c = oracle(p)
        c["area_at_roots"] = "positive"
        with self.assertRaises(ValueError):
            snapshots(p, c)
