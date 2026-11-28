"""Analytic checks for comparing coupled branches with nested, nonuniform time bins."""

import struct
import unittest
from fractions import Fraction as F

from compare_coupled_branches import (
    Bounds,
    ExchangeDifference,
    Face,
    Step,
    compare,
    end_difference,
    event_coverage,
)

ONE = (F(1),) * 9
KEY = (b"D", b"E", (0, 0, 0))
IMAGE = (b"D", b"E", (1, 0, 0))


def word(x):
    return struct.pack(">d", x).hex().encode("ascii")


def cell(volume, mass=0, field=(0, 0, 0), position=0):
    return (
        (word(position), word(volume)),
        tuple(map(word, (mass, 0, 0, 0, 0))),
        tuple(map(word, field)),
    )


def step(left, right, width, start, end, gcl=0, key=KEY):
    face = Face((F(start),) * 9, (F(end),) * 9, (F(gcl),) * 8)
    return Step(left, right, F(width), {key: face}, {b"D": cell(1)})


class CoupledRefinementTests(unittest.TestCase):
    def test_nested_affine_bins_recover_both_signed_and_absolute_heun_exchange(self):
        acc = ExchangeDifference(ONE, F(1, 4))
        coarse = step(0, 4, 1, -1, 3, 8)
        for fine in (step(0, 1, F(1, 4), -1, 0, 2), step(1, 4, F(3, 4), 0, 3, 6)):
            acc.add_bin(coarse, fine)
        report = acc.finish()
        self.assertTrue(report["within_pair_tolerance"])
        for name in ("signed", "absolute_net", "gcl"):
            self.assertEqual(report["scaled"][name][0], (0, 0))

    def test_distinct_periodic_image_faces_cannot_cancel(self):
        acc = ExchangeDifference(ONE, F(1))
        acc.add_bin(step(0, 1, 1, 2, 2), step(0, 1, 1, 2, 2, key=IMAGE))
        report = acc.finish()
        self.assertEqual(report["counts"], dict(face_bins=2, coarse_only=1, fine_only=1))
        self.assertEqual(report["scaled"]["signed"][0], (4, 4))
        self.assertFalse(report["within_pair_tolerance"])

    def test_opposite_errors_in_two_time_bins_are_added_in_magnitude(self):
        acc = ExchangeDifference(ONE, F(1, 2))
        coarse = step(0, 2, 1, 0, 0)
        acc.add_bin(coarse, step(0, 1, F(1, 2), 1, 1))
        acc.add_bin(coarse, step(1, 2, F(1, 2), -1, -1))
        self.assertEqual(acc.finish()["scaled"]["signed"][0], (1, 1))

    def test_equal_signed_integrals_detect_a_nonzero_absolute_net_difference(self):
        acc = ExchangeDifference(ONE, F(1))
        acc.add_bin(step(0, 1, 1, -2, 2), step(0, 1, 1, 0, 0))
        report = acc.finish()
        self.assertEqual(report["scaled"]["signed"][0], (0, 0))
        self.assertEqual(report["scaled"]["absolute_net"][0], (1, 1))
        self.assertFalse(report["within_pair_tolerance"])

    def test_swept_volume_adjustment_cannot_hide_physical_flux(self):
        acc = ExchangeDifference(ONE, F(1))
        acc.add_bin(step(0, 1, 1, 2, 2, -2), step(0, 1, 1, 0, 0))
        result = acc.finish()
        self.assertEqual(result["scaled"]["signed"][0], (2, 2))
        self.assertEqual(result["scaled"]["gcl"][0], (2, 2))
        self.assertFalse(result["within_pair_tolerance"])

    def test_native_step_weight_and_exact_tag_clock_have_separate_error_bounds(self):
        delta = F(1, 1 << 27)
        acc = ExchangeDifference(ONE, F(1))
        acc.add_bin(step(0, 1, 1 - delta, 2, 2), step(0, 1, 1, 2, 2))
        values = acc.finish()["scaled"]
        self.assertEqual(values["signed"][0], (2 * delta, 2 * delta))
        self.assertEqual(values["exact_tag_signed"][0], (0, 0))
        self.assertEqual(values["coarse_signed_clock_bias"][0], (-2 * delta, -2 * delta))
        self.assertEqual(values["coarse_clock_bound"][0], (2 * delta, 2 * delta))
        self.assertEqual(values["fine_clock_bound"][0], (0, 0))
        self.assertEqual(values["signed_with_clock_upper"][0], 4 * delta)

    def test_outward_summation_bounds_unrelated_and_negative_denominators(self):
        acc = Bounds()
        terms = [F(1, 3), -F(1, 7), F(1, 11), -F(1, 17)]
        for value in terms:
            acc.add(value)
        lo, hi = acc.interval()
        self.assertLessEqual(lo, sum(terms))
        self.assertGreaterEqual(hi, sum(terms))
        self.assertLessEqual(hi - lo, F(len(terms), Bounds.grid))

    def test_cell_volume_weighting_and_vector_norm_use_fixed_initial_scales(self):
        eps = F(1, 1 << 15)
        before = {b"a": cell(0.25), b"b": cell(0.75)}
        after = {b"a": cell(0.25, eps, (3 * eps, 4 * eps, 0)), b"b": cell(0.75)}
        result = end_difference(before, after, ONE)
        self.assertEqual(result["gas_l1"][0], eps)
        self.assertEqual(result["gas_max"][0], 4 * eps)
        self.assertEqual(result["field_l1"][:2], [3 * eps / 4, eps])
        self.assertEqual(result["field_vector_max"], [5 * eps] * 2)
        self.assertEqual(result["field_vector_l1"], [5 * eps / 4] * 2)
        self.assertFalse(result["within_pair_tolerance"])

    def test_equal_owner_ids_with_different_geometry_cannot_be_compared(self):
        with self.assertRaisesRegex(ValueError, "same final geometry words"):
            end_difference({b"a": cell(1)}, {b"a": cell(1, position=0.5)}, ONE)

    def test_sample_span_and_largest_gap_use_actual_interior_clocks(self):
        header = dict(roots=[3, 2, 2, 6, 6], bits=3, duration=F(1))
        points = [(3, F(3, 8)), (3, F(3, 8)), (5, F(5, 8))]
        r = event_coverage(header, points, dict(last_tick=8, positive_stage_incidents=3))
        self.assertEqual(r["interior_ticks"], [3, 5])
        self.assertEqual(r["fraction_spanned_by_interior_knots"], [F(1, 2)] * 2)
        self.assertEqual(r["largest_gap_fraction"], [F(1, 2)] * 2)
        self.assertTrue(r["prefix_passed_death"])

    def test_a_boundary_contact_and_an_empty_schedule_have_no_interior_coverage(self):
        header = dict(roots=[3, 2, 2, 6, 6], bits=3, duration=F(1))
        for stages, ambiguous in [((), []), (((2, F(1, 4)),), [2])]:
            r = event_coverage(
                header, stages, dict(last_tick=8, positive_stage_incidents=len(stages))
            )
            self.assertEqual(r["interior_ticks"], [])
            self.assertEqual(r["unconfirmed_positive_ticks"], ambiguous)
            self.assertEqual(r["largest_gap_fraction"], [1, 1])

    def test_a_matching_prefix_cannot_qualify_as_a_full_pair(self):
        header = dict(
            bits=10,
            level=8,
            duration=F(1),
            scales=ONE,
            chosen=1,
            witness=512,
            roots=[2, 1, 1, 3, 3],
            initial="analytic control",
        )
        coarse = [header, step(0, 4, F(1, 256), 0, 0)]
        fine = [dict(header, level=9), step(0, 2, F(1, 512), 0, 0), step(2, 4, F(1, 512), 0, 0)]
        reviews = [
            {
                "measurements": dict(
                    whole_branch=False, last_tick=4, intervals=n, positive_stage_incidents=0
                )
            }
            for n in (1, 2)
        ]
        r = compare(iter(coarse), iter(fine), reviews, "matched-prefix")
        self.assertTrue(r["thresholds_met"])
        self.assertFalse(r["full_pair_meets_agreement_and_de_coverage"])
        with self.assertRaisesRegex(ValueError, "matching physical endpoints and scope"):
            compare(iter(coarse), iter(fine), reviews, "full")

    def test_unmatched_finer_clock_is_rejected_before_flux_allocation(self):
        acc = ExchangeDifference(ONE, F(1))
        with self.assertRaisesRegex(ValueError, "nested fine time bin"):
            acc.add_bin(step(1, 4, 3, 1, 1), step(0, 2, 2, 1, 1))
