"""Analytic checks for centroid and true surface mass exposure."""

import unittest
from fractions import Fraction as F

from s20_mass import (
    add,
    by,
    flux_factors,
    integrate,
    magnitude,
    mass_bounds,
    product,
    scalar,
    trig,
)
from s20_reference import dot, exact, minus, oracle, payload, sqrt_bounds, word


def intersects(a, b):
    return max(a[0], b[0]) <= min(a[1], b[1])


def constant_density(e=9, perm=(0, 1, 2), rho=1):
    p = payload(e, 0, list(perm), True)
    for k in ("rho_x", "rho_y", "rho_z"):
        p["field_parameters"][k] = word(0)
    p["field_parameters"]["rho0"] = word(rho)
    return p


class TransientMassTests(unittest.TestCase):
    def test_absolute_surface_flux_can_exceed_absolute_net_mass_on_triangle(self):
        # Linear point flux has values (-1,1,1) at the three vertices.
        # Its normalized surface absolute integral is 1/2 and its net is 1/3.
        result = mass_bounds(scalar(F(1, 3)), (F(-1), F(1)), F(0), F(1))
        self.assertEqual(result["Jface"], scalar(F(1, 3)))
        self.assertEqual(result["Jcent"], scalar(F(1, 3)))
        self.assertTrue(result["Jsurf"][0] <= F(1, 2) <= result["Jsurf"][1])
        self.assertLess(result["Jface"][1], F(1, 2))

    def test_certified_sine_cosine_quadrants_and_turns(self):
        for n, (sin, cos) in enumerate([(0, 1), (1, 0), (0, -1), (-1, 0)]):
            for shift in (-13, 0, 7):
                t = scalar(F(n, 4) + shift)
                for mode, target in [(False, sin), (True, cos)]:
                    a, b = trig(t, mode)
                    self.assertLessEqual(a, target)
                    self.assertGreaterEqual(b, target)
                    self.assertLess(b - a, F(1, 10**9))
        uncertain = trig((F(-1, 16), F(1, 16)), False)
        self.assertLess(uncertain[0], 0)
        self.assertGreater(uncertain[1], 0)
        # Integral-turn translations preserve the interval, including reduction near a quadrant boundary.
        self.assertEqual(
            trig((F(7, 16), F(9, 16)), True), trig((F(23, 16), F(25, 16)), True)
        )

    def test_midpoint_normal_speed_and_constant_density_match_original_triangle(self):
        p = constant_density()
        cert = oracle(p)
        factors, prefactor, radius = flux_factors(p, cert)
        mid = cert["quantile_polygons"][1]
        s0, s1 = map(F, mid["time_s"])
        self.assertEqual(s0, s1)
        dt = exact(p["dt"])
        d, e = (tuple(map(exact, row["position"])) for row in p["sites"][3:5])
        w = tuple(map(exact, p["sites"][4]["velocity"]))
        v = tuple(exact(p["field_parameters"][k]) for k in ("vx", "vy", "vz"))
        en = tuple(x + s0 * dt * vel for x, vel in zip(e, w))
        disp = minus(en, d)
        nlo, nhi = sqrt_bounds(dot(disp, disp))
        vertices = [[F(pair[0]) for pair in corner] for corner in mid["vertices"]]
        center = tuple(sum(x[j] for x in vertices) / 3 for j in range(3))
        # Differentiate the equal-distance bisector at this actual point.
        raw = dot(v, disp) - dot(w, minus(en, center))
        expected = by(product(tuple(map(F, mid["area"])), (1 / nhi, 1 / nlo)), raw)
        rates = factors(scalar(F(0)))
        computed = by(rates["I_cent"], prefactor / dt)
        self.assertTrue(intersects(expected, computed))
        self.assertEqual(rates["I_cent"], rates["I_surface"])
        self.assertEqual(rates["Jcent"], rates["Jsurf"])
        self.assertGreater(computed[0], 0)
        self.assertGreater(radius[0], 0)

    def test_constant_negative_normal_flux_has_positive_exposures(self):
        p = constant_density(16)
        p["field_parameters"].update(vx=word(0), vy=word(0), vz=word(-1))
        c = oracle(p)
        result = integrate(p, c)
        table = {
            k: tuple(map(F, v)) for k, v in result["physical_mass_exchange"].items()
        }
        self.assertLess(table["I_cent"][1], 0)
        self.assertEqual(table["I_cent"], table["I_surface"])
        for k in ("Jcent", "Jface", "Jsurf"):
            self.assertEqual(table[k], magnitude(table["I_cent"]))
            self.assertGreater(table[k][0], 0)

    def test_translated_density_uses_physical_time_and_point_flux(self):
        p = payload(9, 1, [2, 1, 0], True)
        c = oracle(p)
        factors, prefactor, _ = flux_factors(p, c)
        r = factors(scalar(F(0)))
        # Keep the identical shifted path when removing density variation.
        base = p.copy()
        base["field_parameters"] = {
            **p["field_parameters"],
            **{k: word(0) for k in ("rho_x", "rho_y", "rho_z")},
        }
        flat = flux_factors(base, oracle(base))[0](scalar(F(0)))["I_cent"]
        middle = c["quantile_polygons"][1]
        ts = F(middle["time_s"][0])
        t = ts * exact(p["dt"])
        xyz = tuple(
            sum(F(row[k][0]) for row in middle["vertices"]) / 3 for k in range(3)
        )
        fp = {k: exact(v) for k, v in p["field_parameters"].items()}

        def density_at(time):
            rho = scalar(fp["rho0"])
            for i, coord in enumerate(("x", "y", "z")):
                rho = add(
                    rho,
                    by(
                        trig(scalar(xyz[i] - fp["v" + coord] * time), i == 1),
                        fp["rho_" + coord],
                    ),
                )
            return rho

        self.assertTrue(intersects(r["I_cent"], product(flat, density_at(t))))
        self.assertFalse(intersects(r["I_cent"], product(flat, density_at(ts))))
        self.assertGreater(prefactor, 0)

    def test_mandatory_zero_mass_and_wrong_geometry_are_rejected(self):
        p = constant_density(rho=0)
        c = oracle(p)
        with self.assertRaisesRegex(ValueError, "density is strictly positive"):
            flux_factors(p, c)
        p = constant_density(rho=1)
        with self.assertRaisesRegex(ValueError, "original periodic path"):
            flux_factors(p, c)
        p = payload(9, 0, [0, 1, 2], False)
        with self.assertRaisesRegex(ValueError, "original periodic path"):
            flux_factors(p, oracle(p))

    def test_separate_surface_and_centroid_bounds_and_root_uncertainty(self):
        p = payload(28, -1, [1, 0, 2], True)
        r = integrate(p, oracle(p))
        self.assertEqual(
            sorted(r["physical_mass_exchange"]),
            sorted(["I_cent", "I_surface", "Jcent", "Jface", "Jsurf"]),
        )
        for k in ("Jcent", "Jsurf"):
            lo, hi = map(F, r["physical_mass_exchange"][k])
            self.assertGreater(lo, 0)
            self.assertLessEqual((hi - lo) / lo, F(1, 1000))
            self.assertLessEqual(F(r["root_neighborhood_bounds"][k]), lo / 10000)
        self.assertGreaterEqual(len(r["levels"]), 2)
