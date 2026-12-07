"""Analytic checks for comparing coupled branches with nested, nonuniform time bins."""

import struct
import unittest
from fractions import Fraction as F
from math import ceil, floor

from clip_exchange_window import integrate
from review_contact_path import extra_ticks, sampling_code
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
    def test_refined_clock_outer_guards_and_interior_ticks_survive_level_doubling(self):
        grid = 1 << 20
        birth, death = F(100001 * 16 + 1, grid * 16), F(101301 * 16 - 1, grid * 16)
        witness = 100653
        previous = set()
        for level, spacing in ((8, 32), (9, 16), (10, 8)):
            regular = set(range(0, grid + 1, grid >> level))
            added = extra_ticks(20, level, witness, birth, death, 2)
            expected = {100001, 101301, witness} | set(range(100000 + spacing, 101301, spacing))
            self.assertEqual(added, sorted(expected - regular))
            self.assertTrue(previous <= regular.union(added))
            previous = regular.union(added)

    def test_local_refinement_saturates_without_zero_or_duplicate_steps(self):
        grid = 1 << 20
        birth, death = F(0), F(2 * (1 << 40) + 1, 1 << 60)
        self.assertEqual(extra_ticks(20, 8, 1, birth, death, 2), [1, 2, 3])
        self.assertEqual(extra_ticks(20, 20, 1, birth, death, 2), [])
        right = extra_ticks(20, 8, grid - 1, 1 - F(3, grid), F(1), 2)
        self.assertEqual(right, [grid - 3, grid - 2, grid - 1])
        with self.assertRaisesRegex(ValueError, "interior clock"):
            extra_ticks(20, 8, 3, birth, death, 2)

    def test_archived_uniform_and_witness_labels_keep_their_original_meaning(self):
        for name, code, witness in (("uniform", 0, False), ("witness", 1, True)):
            self.assertEqual(sampling_code({"witness": witness}), code)
            self.assertEqual(sampling_code({"witness": witness, "clock_mode": name}), code)
            self.assertEqual(
                extra_ticks(10, 8, 3, F(1, 1024), F(7, 1024), code), [3] if witness else []
            )
        self.assertEqual(sampling_code({"witness": True, "clock_mode": "contact-refined"}), 2)
        with self.assertRaisesRegex(ValueError, "requested clock mode"):
            sampling_code({"witness": False, "clock_mode": "contact-refined"})

    def test_refined_contact_integrates_a_compact_positive_pulse_at_three_levels(self):
        grid = 1 << 20
        a, b, witness = 100100, 101124, 100612
        birth, death = F(a, grid), F(b, grid)
        analytic = (death - birth) / 6

        def error(level, mode):
            added = extra_ticks(20, level, witness, birth, death, mode)
            ticks = sorted(set(range(0, grid + 1, grid >> level)).union(added))
            values = []
            for k in ticks:
                x = F(k - a, b - a)
                values.append(max(0, x * (1 - x)))
            measured = sum(
                F(right - left, 2 * grid) * (u + v)
                for left, right, u, v in zip(ticks, ticks[1:], values, values[1:])
            )
            return abs(measured / analytic - 1)

        self.assertGreater(error(8, 1), F(1, 100))
        coarse, middle, fine = [error(level, 2) for level in (8, 9, 10)]
        self.assertTrue(0 < fine < middle < coarse < F(1, 100))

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

    def test_matched_and_rounded_bins_retain_per_bin_outward_bounds(self):
        acc = ExchangeDifference((F(3),) * 9, F(1, 2))
        coarse = step(0, 2, 1, 2, 2, 2)
        acc.add_bin(coarse, step(0, 1, F(1, 2), 1, 1, 0))
        acc.add_bin(coarse, step(1, 2, F(7, 16), 2, 2, 3))

        def intervals(*terms):
            low = sum(floor(x * Bounds.grid) for x in terms)
            high = sum(ceil(x * Bounds.grid) for x in terms)
            return F(low, Bounds.grid), F(high, Bounds.grid)

        values = acc.finish()["scaled"]
        native = intervals(F(1, 6), F(1, 24))
        self.assertEqual(values["signed"], [native] * 9)
        self.assertEqual(values["absolute_net"], [native] * 9)
        self.assertEqual(values["exact_tag_signed"], [intervals(F(1, 6))] * 9)
        self.assertEqual(values["exact_tag_absolute_net"], [intervals(F(1, 6))] * 9)
        self.assertEqual(values["coarse_clock_bound"], [(0, 0)] * 9)
        self.assertEqual(values["coarse_signed_clock_bias"], [(0, 0)] * 9)
        self.assertEqual(values["fine_clock_bound"], [intervals(F(1, 24))] * 9)
        self.assertEqual(values["fine_signed_clock_bias"], [intervals(-F(1, 24))] * 9)
        self.assertEqual(values["gcl"], [intervals(F(1, 3), F(2, 3))] * 8)

    def test_clipped_integer_ratios_match_rational_integrals_and_directed_rounding(self):
        scales = tuple(F(i + 2, i + 1) for i in range(9))
        tick = F(1, 6)
        coarse = step(0, 7, F(9, 8), -F(1, 3), F(5, 7), -F(2, 5))
        fine = step(1, 5, F(11, 14), F(11, 13), -F(17, 19), F(5, 13))
        acc = ExchangeDifference(scales, tick)
        acc.add_bin(coarse, fine)

        cs, cj = integrate(-F(1, 3), F(5, 7), F(1), F(1, 7), F(5, 7))
        fs, fj = integrate(F(11, 13), -F(17, 19), F(1))
        coarse_tag, fine_tag = 7 * tick, 4 * tick
        coarse_clock, fine_clock = coarse.h - coarse_tag, fine.h - fine_tag
        expected = dict(
            signed=abs(coarse.h * cs - fine.h * fs),
            absolute_net=abs(coarse.h * cj - fine.h * fj),
            exact_tag_signed=abs(coarse_tag * cs - fine_tag * fs),
            exact_tag_absolute_net=abs(coarse_tag * cj - fine_tag * fj),
            coarse_clock_bound=abs(coarse_clock) * cj,
            fine_clock_bound=abs(fine_clock) * fj,
            coarse_signed_clock_bias=coarse_clock * cs,
            fine_signed_clock_bias=fine_clock * fs,
            gcl=abs(F(4, 7) * -F(2, 5) - F(5, 13)),
        )
        actual = acc.finish()["scaled"]
        for name, value in expected.items():
            with self.subTest(field=name):
                grids = [value * Bounds.grid / scale for scale in scales[:len(actual[name])]]
                self.assertEqual(actual[name], [(F(floor(v), Bounds.grid), F(ceil(v), Bounds.grid)) for v in grids])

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
