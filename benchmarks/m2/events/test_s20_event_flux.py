"""Controls for the certified moving-triangle space/time integration."""

import math
import unittest
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as F
from types import SimpleNamespace

from review_event_flux import GaussianContact, integrate_bin
from s20_contact_clock import Contact, reciprocal
from s20_event_flux import CHANNELS, LABELS, Rule, decode, dispositions, emit, weight
from s20_flux_interval import Arithmetic
from s20_reference import oracle, payload, word


def example(depth=16, shift=0, axes=(0, 1, 2)):
    literal = payload(depth, shift, axes, True)
    return literal, oracle(literal)


class EventFluxTests(unittest.TestCase):
    def test_two_workers_preserve_all_bin_words_and_order(self):
        literal, cert = example(28)
        rule = Rule(Contact(literal, cert, 80))
        serial = rule.integrate(4, 2)
        with ProcessPoolExecutor(max_workers=2) as pool:
            parallel = rule.integrate(4, 2, pool)
        self.assertEqual(parallel, serial)
        self.assertNotEqual(parallel["intervals"][0], parallel["intervals"][-1])

    def test_quartic_exposure_across_all_registered_bins(self):
        for count in (32, 64, 128):
            grid = [F(2 * i, count) - 1 for i in range(count + 1)]
            weights = [weight(left, grid[i + 1]) for i, left in enumerate(grid[:-1])]
            self.assertTrue(all(w > 0 for w in weights))
            self.assertEqual(weights, list(reversed(weights)))
            self.assertEqual(sum(weights), F(16, 15))
        self.assertEqual(weight(F(-1), F(-1)), 0)

    def test_root_vertices_collapse_and_outer_intervals_exclude_the_event(self):
        literal, cert = example()
        path = Contact(literal, cert, 80)
        for z in (F(-1), F(1)):
            _, vertices, center, _, _, _ = path.chart(z, z)
            self.assertEqual(vertices, [path.origin_box] * 3)
            self.assertEqual(center, path.origin_box)
        ext = path.outside()
        self.assertEqual(
            ext["provably_absent"], [["0", ext["birth"][0]], [ext["death"][1], "1"]]
        )
        self.assertEqual(
            F(ext["positive_width_lower"]), F(ext["death"][0]) - F(ext["birth"][1])
        )

    def test_quarter_polygons_intersect_original_rational_certificate(self):
        literal, cert = example(9, 1, (2, 1, 0))
        path = Contact(literal, cert, 80)
        for z, record in zip((F(-1, 2), F(0), F(1, 2)), cert["quantile_polygons"]):
            _, vertices, _, _, _, _ = path.chart(z, z)
            for actual, expected in zip(vertices, record["vertices"]):
                for v, p in zip(actual, expected):
                    lo, hi = path.arithmetic.fractions(v)
                    self.assertLessEqual(max(lo, F(p[0])), min(hi, F(p[1])))
                    self.assertLess(hi - lo, F(1, 1 << 250))

    def test_shortest_shifted_root_is_retained_at_all_precisions(self):
        literal, cert = example(28, -1, (1, 2, 0))
        previous = None
        qa, qb, qc = map(F, cert["predicate_coefficients"])
        radicand = qb**2 / (4 * qa**2) - qc / qa
        for digits in (80, 160, 320):
            path = Contact(literal, cert, digits)
            lo, hi = path.radius
            self.assertGreater(lo, 0)
            self.assertLessEqual(lo * lo, radicand)
            self.assertGreaterEqual(hi * hi, radicand)
            if previous:
                self.assertGreaterEqual(lo, previous[0])
                self.assertLessEqual(hi, previous[1])
            previous = path.radius

    def test_moving_spacetime_slab_contains_its_interior_vertices(self):
        path = Contact(*example(9), 80)
        _, hull, _, _, _, _ = path.chart(F(-3, 4), F(1, 4))
        for z in (F(-3, 4), F(-2, 5), F(0), F(1, 4)):
            _, vertices, _, _, _, _ = path.chart(z, z)
            for outer, inner in zip(hull, vertices):
                for (lo, hi), (p, q) in zip(outer, inner):
                    self.assertLessEqual(lo, p)
                    self.assertGreaterEqual(hi, q)

    def test_independent_cross_product_area_and_two_zero_roots(self):
        literal, cert = example(28)
        geometry = GaussianContact(literal, cert)
        for z in (-1, 1):
            area, _, _ = geometry.section(z)
            self.assertEqual(area, 0.0)
        for z, record in zip((-0.5, 0, 0.5), cert["quantile_polygons"]):
            area, _, _ = geometry.section(z)
            lo, hi = map(F, record["area"])
            margin = 32 * F.from_float(math.ulp(1.0))
            self.assertGreater(area, 0)
            self.assertGreaterEqual(F.from_float(area), lo * (1 - margin))
            self.assertLessEqual(F.from_float(area), hi * (1 + margin))

    def test_gaussian_time_weights_integrate_even_moments(self):
        path = SimpleNamespace(
            radius_time=0.25,
            instant=lambda z, order: [(1 - z * z) ** 2 * z * z, (1 - z * z) ** 2],
        )
        exact = (F(4, 105), F(4, 15))
        for order in (8, 12, 16):
            measured = [integrate_bin(path, i, 4, order) for i in range(4)]
            for column, ref in zip(zip(*measured), exact):
                self.assertAlmostEqual(math.fsum(column), float(ref), places=14)

    def test_signed_reversal_preserves_positive_absolute_time_integral(self):
        a = Arithmetic(80)

        def slab(left, right, _order):
            box = a.bounds(left, right)
            return [box, a.abs(box)] + [a.zero] * (len(LABELS) - 2)

        rule = SimpleNamespace(a=a, path=SimpleNamespace(time_scale=a.one), slab=slab)
        row = Rule.integrate(rule, 4, 8)
        total = [a.fractions(v) for v in decode(row["integrals"])]
        self.assertLessEqual(total[0][0], 0)
        self.assertGreaterEqual(total[0][1], 0)
        self.assertGreater(total[1][0], 0)
        self.assertLessEqual(total[1][0], F(1, 3))
        self.assertGreaterEqual(total[1][1], F(1, 3))
        self.assertEqual(
            [
                sum(q)
                for q in zip(
                    *[[int(pair[0], 16) for pair in b] for b in row["intervals"]]
                )
            ],
            [int(pair[0], 16) for pair in row["integrals"]],
        )

    def test_actual_signed_surface_and_centroid_gaussian_bin_in_enclosures(self):
        literal, cert = example(9)
        path = Contact(literal, cert, 80)
        rule = Rule(path)
        left, right = F(-1, 2), F(-7, 16)
        hull = rule.slab(left, right, 4)
        factor = path.arithmetic.mul(
            path.time_scale, path.arithmetic.bounds(weight(left, right))
        )
        measured = integrate_bin(GaussianContact(literal, cert), 8, 32, 8)
        area = measured[-1]
        self.assertGreater(area, 0)
        self.assertEqual(len(measured), len(hull))
        for x, q in zip(measured, hull):
            lo, hi = map(
                float, path.arithmetic.fractions(path.arithmetic.mul(factor, q))
            )
            self.assertLessEqual(max(0.0, lo - x, x - hi), 512 * math.ulp(1.0) * area)

    def test_zero_and_uncertain_channels_have_distinct_relative_dispositions(self):
        pairs = dict.fromkeys(LABELS, (0, 0))
        root = dict.fromkeys(LABELS, 0)
        for key in ("Jcent/mass", "Jface/mass", "Jsurf/mass", "Jarea"):
            pairs[key] = (10000, 10000)
        result, issues = dispositions(pairs, root)
        self.assertFalse(issues)
        self.assertEqual(result["mass"]["surface_exposure"], "positive")
        self.assertEqual(result["energy"]["surface_exposure"], "certified_zero")
        pairs["Jsurf/energy"] = (0, 1)
        result, issues = dispositions(pairs, root)
        self.assertEqual(result["energy"]["surface_exposure"], "relative_unresolved")
        self.assertIn("energy has no certified positive or exact-zero exposure", issues)
        self.assertEqual(int(result["energy"]["minimum_global_scale"], 16), 10000)

    def test_root_budget_and_mandatory_mass_lower_bound(self):
        pairs = dict.fromkeys(LABELS, (0, 0))
        for key in ("Jcent/mass", "Jface/mass", "Jsurf/mass", "Jarea"):
            pairs[key] = (10000, 10000)
        roots = dict.fromkeys(LABELS, 0)
        roots["Jarea"] = 1
        self.assertFalse(dispositions(pairs, roots)[1])
        roots["Jarea"] = 2
        pairs["Jcent/mass"] = (0, 10000)
        issues = dispositions(pairs, roots)[1]
        self.assertIn("Jarea positivity, width or root-strip budget", issues)
        self.assertIn("Jcent/mass positivity, width or root-strip budget", issues)

    def test_signed_dyadic_ledger_roundtrip(self):
        original = [(-(1 << 713) + 5, -1), (0, 0), (0, 1), (1 << 900, (1 << 900) + 7)]
        self.assertEqual(decode(emit(original)), original)
        self.assertEqual(len(LABELS), 5 * len(CHANNELS) + 1)

    def test_invalid_time_or_unresolved_cone_is_rejected(self):
        literal, cert = example()
        path = Contact(literal, cert, 80)
        with self.assertRaisesRegex(ValueError, "inside"):
            path.chart(F(0), F(3, 2))
        with self.assertRaisesRegex(ArithmeticError, "positive cone"):
            reciprocal(path.arithmetic, (-1, 2))
        literal["sites"][5]["velocity"][0] = word(1)
        with self.assertRaisesRegex(ValueError, "stationary catalog"):
            Contact(literal, cert, 80)
