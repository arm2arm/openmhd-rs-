"""Analytic controls for comparing committed face exchange to a spacetime reference."""

import gzip
import hashlib
import json
import struct
import tarfile
import tempfile
import unittest
from copy import deepcopy
from fractions import Fraction as F
from pathlib import Path

from compare_event_bins import (
    CHANNELS,
    GRID,
    KINDS,
    ZERO,
    Dose,
    clipped_moments,
    compare,
    decode_band,
    event_boundaries,
    ladder,
    native_steps,
    outward,
    project,
    reference_rows,
    summarize_channel,
    trend,
    verify_single_macro_replay,
)
from review_exchange_path import macro_knots, macro_spans


def points(*args):
    return [(F(x), F(x)) for x in args]


def bands(name, signed=ZERO, absolute=ZERO, spatial=ZERO, surface_net=ZERO, surface_abs=ZERO):
    return dict(
        zip((k + "/" + name for k in KINDS), (signed, absolute, spatial, surface_net, surface_abs))
    )


def coefficient(radius):
    return (1, -1, F(1, 4) - radius**2)


def sample_ladder_level(level):
    inputs = {
        k: "p"
        for k in (
            "literal.json",
            "certificate.json",
            "area.json",
            "mass.json",
            "initial.gz",
            "initial-review.json",
            "spacetime.json.gz",
            "native.gz",
            "native-review.json",
        )
    }
    return dict(
        level=level,
        branch="contact-refined",
        schema="m2c-analytic-exchange-spacetime-bins-v1",
        face="toy",
        passed=True,
        positive_stages=2,
        origins=dict(
            native_uuid=str(level),
            native_review_uuid="r" + str(level),
            inputs=inputs,
            branch="contact-refined",
            level=level,
            initial_uuid="initial",
            spacetime_uuid="oracle",
        ),
        bins=[dict(physical_left=i, physical_right=i + 1) for i in range(130)],
        channels={
            k: dict(
                fixed_scale="1",
                sum_absolute_errors_over_fixed_scale={"surface_signed": [str(F(1, 2**level))] * 2},
            )
            for k in CHANNELS
        },
    )


class EventBinTests(unittest.TestCase):
    def test_original_uniform_clock_compares_against_the_verified_space_time_ledger(self):
        archive = Path(__file__).with_name("bins_regression_case.tar.gz")
        self.assertEqual(
            hashlib.sha256(archive.read_bytes()).hexdigest(),
            "03e5888639193d9f8975fbaab15e9afb1c2107ca7518971c4155a10a460957ee",
        )
        names = {
            "literal.json", "certificate.json", "area.json", "mass.json", "origins.json",
            "native.gz", "native-review.json", "initial.gz", "initial-review.json",
            "spacetime.json.gz",
        }
        with tempfile.TemporaryDirectory() as directory, tarfile.open(archive) as saved:
            root = Path(directory)
            self.assertEqual(sorted(saved.getnames()), sorted(names))
            for name in names:
                (root / name).write_bytes(saved.extractfile(name).read())
            report = compare(root)
            self.assertEqual(report["branch"], "uniform")
            self.assertEqual(report["level"], 10)
            self.assertEqual(report["positive_stages"], 0)
            self.assertEqual(len(report["bins"]), 130)
            self.assertFalse(report["channels"]["area"]["positive_transient"]["Jarea"]["passed"])
            self.assertFalse(report["passed"])

            document = json.loads(gzip.decompress((root / "spacetime.json.gz").read_bytes()))
            certificate = json.loads((root / "certificate.json").read_bytes())
            roles = ("literal", "certificate", "area", "mass")
            hashes = {
                role: hashlib.sha256((root / (role + ".json")).read_bytes()).hexdigest()
                for role in roles
            }
            duration = F(document["reference"]["physical_dt"])
            for invalid in (
                {name + ".json": value for name, value in hashes.items()},
                dict(hashes, mass=hashes["area"]),
            ):
                with self.assertRaisesRegex(ValueError, "verified space/time reference identity"):
                    reference_rows(document, certificate, invalid, duration)

    def test_root_enclosures_reverse_order_on_negative_z(self):
        r, delta = F(1, 4), F(1, 2**60)
        edges = event_boundaries(F(2), coefficient(r), [r - delta, r + delta], 4)
        self.assertEqual(edges[1], (F(1, 2) - 2 * delta, F(1, 2) + 2 * delta))
        self.assertEqual(edges[2], (F(3, 4) - delta, F(3, 4) + delta))
        self.assertEqual(edges[3], (F(1), F(1)))
        self.assertEqual(edges[4], (F(5, 4) - delta, F(5, 4) + delta))
        self.assertEqual(edges[5], (F(3, 2) - 2 * delta, F(3, 2) + 2 * delta))
        self.assertEqual([edges[0], edges[-1]], points(0, 2))

    def test_relative_root_width_can_fail_inside_the_global_allowance(self):
        r, delta = F(1, 2**24), F(1, 2**40)
        self.assertLess(2 * delta, F(1, 10**10))
        with self.assertRaisesRegex(ValueError, "event-relative root width"):
            event_boundaries(F(1), coefficient(r), [r - delta, r + delta], 8)

    def test_radius_must_enclose_the_original_quadratic_root(self):
        with self.assertRaisesRegex(ValueError, "enclosed algebraic radius"):
            event_boundaries(F(1), coefficient(F(1, 4)), [F(1, 5), F(1, 5)], 4)

    def test_clipped_linear_zero_crossing_and_uncertain_strips(self):
        signed, absolute = clipped_moments(F(0), F(1), -2, 2, (0, F(1, 4)), (F(3, 4), 1))
        self.assertEqual(signed, (-F(3, 8), F(3, 8)))
        self.assertEqual(absolute, (F(1, 4), F(1)))
        signed, absolute = clipped_moments(F(0), F(1), -2, 2, (F(1, 4),) * 2, (F(3, 4),) * 2)
        self.assertEqual(signed, ZERO)
        self.assertEqual(absolute, (F(1, 4),) * 2)

    def test_native_weight_and_clock_budget_are_allocated_to_the_same_bins(self):
        rows = project([(F(0), F(1), F(3, 4), (2,), (2,))], points(0, F(1, 2), 1), ("mass",), 16)
        for (dose,) in rows:
            self.assertEqual(dose.signed, (12, 12))
            self.assertEqual(dose.tag_signed, (16, 16))
            self.assertEqual(dose.absolute, (12, 12))
            self.assertEqual(dose.clock, 4)

    def test_outside_leakage_is_retained_before_birth_and_after_death(self):
        rows = project(
            [(F(0), F(1), F(1), (0,), (4,))], points(0, F(1, 4), F(3, 4), 1), ("area",), 8
        )
        self.assertEqual([r[0].absolute for r in rows], [(1, 1), (8, 8), (7, 7)])

    def test_shared_strips_enclose_a_transfer_on_either_side(self):
        edges = [(F(0), F(0)), (F(3, 8), F(5, 8)), (F(1), F(1))]
        rows = project([(F(0), F(1), F(1), (2,), (2,))], edges, ("mass",), 8)
        for (dose,) in rows:
            self.assertEqual(dose.absolute, (6, 10))
        for boundary in (F(3, 8), F(1, 2), F(5, 8)):
            for (d,), width in zip(rows, (boundary, 1 - boundary)):
                self.assertLessEqual(d.absolute[0], 16 * width)
                self.assertGreaterEqual(d.absolute[1], 16 * width)

    def test_gapped_native_steps_and_overlapping_bins_reject(self):
        with self.assertRaisesRegex(ValueError, "continuous native clock"):
            project(
                [(0, F(1, 2), F(1, 2), (1,), (1,)), (F(3, 4), 1, F(1, 4), (0,), (0,))],
                points(0, 1),
                ("area",),
                64,
            )
        with self.assertRaisesRegex(ValueError, "ordered physical boundaries"):
            project([], [(0, 0), (F(1, 4), F(3, 4)), (F(1, 2), 1), (2, 2)], ("area",), 64)
        with self.assertRaisesRegex(ValueError, "complete projection domain"):
            project([], points(0, 1), ("area",), 64)

    def test_cancelling_momentum_errors_remain_in_the_time_bin_norm(self):
        channel = "momentum_x"
        empty = bands(channel)
        measured = [
            Dose(),
            Dose(signed=(3, 3), absolute=(3, 3)),
            Dose(signed=(-3, -3), absolute=(3, 3)),
            Dose(),
        ]
        stats, rows = summarize_channel(channel, measured, [empty] * 4, empty, {}, 1, 1)
        self.assertEqual(
            stats["sum_absolute_errors_over_fixed_scale"]["surface_signed"], ["6", "6"]
        )
        self.assertFalse(stats["zero_exposure_passed"])
        self.assertFalse(stats["passed"])
        self.assertEqual(rows[1]["differences"]["surface_signed"], ["3", "3"])
        self.assertEqual(rows[2]["differences"]["surface_signed"], ["-3", "-3"])

    def test_pointwise_surface_exposure_and_net_exposure_remain_distinct(self):
        name = "induction_z"
        zero = bands(name)
        target = bands(name, surface_abs=(5, 5))
        stats, rows = summarize_channel(name, [Dose()] * 3, [zero, target, zero], target, {}, 1, 1)
        self.assertEqual(stats["exposure_status"], "positive")
        self.assertEqual(
            stats["sum_absolute_errors_over_fixed_scale"]["surface_signed"], ["0", "0"]
        )
        self.assertEqual(rows[1]["differences"]["surface_cancellation"], ["5", "5"])
        self.assertTrue(stats["passed"])

    def test_absolute_gate_for_an_exact_zero_and_unresolved_nonnegative_exposure(self):
        name = "induction_x"
        zero = bands(name)
        ok, _ = summarize_channel(name, [Dose()] * 3, [zero] * 3, zero, {}, 1, 1)
        self.assertTrue(ok["passed"])
        uncertain = bands(name, surface_abs=(0, 1))
        bad, _ = summarize_channel(
            name, [Dose()] * 3, [zero, uncertain, zero], uncertain, {}, 100000, 1
        )
        self.assertEqual(bad["exposure_status"], "unresolved")
        self.assertFalse(bad["reference_width_passed"])

    def test_reference_must_meet_both_fixed_and_relative_scales(self):
        name = "momentum_z"
        zero = bands(name)
        narrow = bands(name, spatial=(0, 1), surface_abs=(20, 20))
        fixed, _ = summarize_channel(name, [Dose()] * 3, [zero, narrow, zero], narrow, {}, 100, 1)
        self.assertFalse(fixed["reference_width_passed"])
        broad = bands(name, spatial=(0, 3), surface_abs=(20, 20))
        relative, _ = summarize_channel(
            name, [Dose()] * 3, [zero, broad, zero], broad, {}, 100000, 1
        )
        self.assertFalse(relative["reference_width_passed"])

    def test_area_inside_and_whole_require_independent_positive_normalizations(self):
        zero, target = {"Jarea": ZERO}, {"Jarea": (10000, 10000)}
        rows = [
            Dose(),
            Dose(signed=(10000, 10000), absolute=(10000, 10000)),
            Dose(signed=(101, 101), absolute=(101, 101)),
        ]
        info, _ = summarize_channel(
            "area", rows, [zero, target, zero], target, {"Jarea": 1}, 1, 1000000
        )
        a = info["positive_transient"]["Jarea"]
        self.assertEqual(a["inside_relative_error_upper"], "0")
        self.assertEqual(a["whole_relative_error_upper"], "101/10000")
        self.assertFalse(a["passed"])
        with self.assertRaisesRegex(ValueError, "mandatory positive"):
            summarize_channel("area", [Dose()] * 3, [zero] * 3, zero, {"Jarea": 0}, 1, 100)

    def test_signed_zero_does_not_waive_positive_mass_and_root_budget(self):
        zero = bands("mass")
        positive = bands(
            "mass", absolute=(10000, 10000), surface_net=(10000, 10000), surface_abs=(10000, 10000)
        )
        rows = [Dose(), Dose(absolute=(10000, 10000)), Dose()]
        stats, _ = summarize_channel(
            "mass",
            rows,
            [zero, positive, zero],
            positive,
            {"Jcent/mass": 1, "Jsurf/mass": 2},
            1,
            10**7,
        )
        self.assertTrue(stats["positive_transient"]["Jcent/mass"]["passed"])
        self.assertFalse(stats["positive_transient"]["Jsurf/mass"]["passed"])
        with self.assertRaisesRegex(ValueError, "mandatory positive"):
            summarize_channel("mass", [Dose()] * 3, [zero] * 3, zero, {}, 1, 1)

    def test_hex_endpoints_and_negative_directed_rounding(self):
        self.assertEqual(outward((-F(1, 3), F(1, 3)), 8), (-3, 3))
        self.assertEqual(decode_band(["-a", "a"]), (-10, 10))
        for bad in (["-0", "a"], ["2", "1"], ["00", "a"]):
            with self.assertRaisesRegex(ValueError, "canonical"):
                decode_band(bad)

    def test_oriented_geometric_sweep_uses_area_and_reported_normal_speed(self):
        def word(x):
            return struct.pack(">d", x).hex()

        zero = word(0.0)
        absent = "STAGE 0 " + zero + " " + zero + " 1 0 " + " ".join([zero] * 9)
        face = f"FACE {GRID} 8 owner neighbour " + " ".join([zero] * 6 + [word(-2.0)])
        present = f"STAGE {GRID} {word(1.)} {word(1.)} 0 1 " + " ".join([word(3.0)] + [zero] * 8)
        step = f"STEP 0 {GRID} {word(1.)} {word(0.5)}"
        raw = "\n".join([absent, face, present, step]).encode()
        (result,) = native_steps(raw, F(1))
        self.assertEqual(result[:3], (0, 1, 1))
        self.assertEqual(dict(zip(CHANNELS, result[-1]))["sweep"], -6)
        self.assertEqual(dict(zip(CHANNELS, result[-1]))["area"], 3)
        with self.assertRaisesRegex(ValueError, "face/speed association"):
            list(native_steps("\n".join([absent, present, step]).encode(), F(1)))

    def test_error_trend_requires_separated_enclosures(self):
        self.assertEqual(trend(("3/8", "1/2"), ("1/8", "1/4")), "decreased")
        self.assertEqual(trend(("1/8", "1/4"), ("3/8", "1/2")), "increased")
        self.assertEqual(trend(("1/8", "1/4"), ("1/5", "3/8")), "overlapping_bounds")
        self.assertEqual(trend(("0", "0"), ("0", "0")), "unchanged")
        with self.assertRaisesRegex(ValueError, "ordered nonnegative"):
            trend(("0", "1"), ("2", "1"))

    def test_ladder_cannot_mix_literals_or_reuse_a_native_identity(self):
        inputs = list(map(sample_ladder_level, (8, 9, 10)))
        self.assertEqual(ladder(inputs)["physical_surface_trend"], ["decreased", "decreased"])
        changed = deepcopy(inputs)
        changed[2]["origins"]["inputs"]["literal.json"] = "changed"
        with self.assertRaisesRegex(ValueError, "same physical bins"):
            ladder(changed)
        inputs[2]["origins"]["native_uuid"] = inputs[1]["origins"]["native_uuid"]
        with self.assertRaisesRegex(ValueError, "distinct complete"):
            ladder(inputs)

    def test_macro_spans_verify_independent_local_limits_and_both_physical_endpoints(self):
        def word(x):
            return struct.pack(">d", x).hex()

        lines = ["PARTITION 2 10 21"]
        for j in range(2):
            lines.append(
                f"MACRO {j} {j * GRID} {(j + 1) * GRID} 20 {word(j / 2)} {word((j + 1) / 2)} {word(0.5)}"
            )
        self.assertEqual(
            macro_spans(iter(lines), F(1), 10, 2), [(0, GRID, 20), (GRID, 2 * GRID, 20)]
        )
        for field, value in [(2, "0"), (4, "19"), (5, word(0)), (6, word(0.75)), (7, word(1))]:
            changed = lines[-1].split()
            changed[field] = value
            with self.assertRaisesRegex(ValueError, "both macro endpoints"):
                macro_spans(iter([*lines[:-1], " ".join(changed)]), F(1), 10, 2)
        for args in [(10, True), (9, 2), (10, 3)]:
            with self.assertRaisesRegex(ValueError, "registered macro partition"):
                macro_spans(iter(lines), F(1), *args)

    def test_contact_knots_follow_local_grid_changes_and_include_the_shared_boundary(self):
        roots = [(F(29, 64), F(29, 64)), (F(37, 64), F(37, 64))]
        spans = [(0, 16, 4), (16, 32, 3)]
        self.assertEqual(
            macro_knots(spans, 2, roots), [0, 4, 8, 12, 14, 15, 16, 18, 20, 24, 28, 32]
        )
        finer = [(j * 16, (j + 1) * 16, 4) for j in range(4)]
        finer_knots = macro_knots(finer, 2, roots)
        self.assertEqual([k for k in finer_knots if 29 <= k <= 37], list(range(29, 38)))
        self.assertEqual(finer_knots.count(32), 1)

    def test_single_macro_replay_requires_the_original_flux_and_time_weight_bytes(self):
        h = b"CLOCK 20 10 11 2 48 1 2 3 4\n"
        body = (
            b"FACE 11 8 D E\nSTAGE 11 actual_rates\nSTEP 10 11 actual_weight\nEXCHANGE 1 totals\n"
        )
        before = h + body
        after = (
            b"PARTITION 1 10 20\nMACRO 0 lo hi bits t0 t1 h\n" + h.replace(b"11 2", b"11 3") + body
        )
        verify_single_macro_replay(after, before)
        for token in (b"actual_rates", b"actual_weight", b"EXCHANGE 1", b"11 3"):
            with self.assertRaisesRegex(ValueError, "single-macro replay"):
                verify_single_macro_replay(after.replace(token, b"changed"), before)

    def test_macro_convergence_requires_new_physical_samples_and_two_strict_decreases(self):
        reports = []
        for count in (1, 2, 4):
            row = sample_ladder_level(10)
            row.update(schema="m2c-prescribed-macro-spacetime-bins-v1", branch="macro-resolved")
            p = row["origins"]
            p.update(
                branch=row["branch"],
                macro_count=count,
                native_uuid=f"n{count}",
                native_review_uuid=f"r{count}",
                baseline_uuid="old",
                baseline_review_uuid="old-review",
            )
            p["inputs"].update({"baseline.gz": "b", "baseline-review.json": "c"})
            ticks = list(range(count * 7, count * 8 + 1))
            row.update(
                positive_stages=len(ticks),
                macro_partition={
                    "count": count,
                    "grid": count * GRID,
                    "spans": [[j * GRID, (j + 1) * GRID, 20] for j in range(count)],
                    "positive_ticks": ticks,
                },
            )
            for channel in row["channels"].values():
                channel["sum_absolute_errors_over_fixed_scale"]["surface_signed"] = [
                    str(F(1, count))
                ] * 2
            reports.append(row)
        self.assertTrue(ladder(reports, macro=True)["macro_time_refinement_passed"])
        bad = deepcopy(reports)
        bad[2]["channels"] = deepcopy(bad[1]["channels"])
        plateau = ladder(bad, macro=True)
        self.assertEqual(plateau["physical_surface_trend"], ["decreased", "unchanged"])
        self.assertFalse(plateau["macro_time_refinement_passed"])
        bad = deepcopy(reports)
        bad[-1]["macro_partition"]["positive_ticks"] = [
            2 * k for k in bad[1]["macro_partition"]["positive_ticks"]
        ]
        bad[-1]["positive_stages"] = bad[1]["positive_stages"]
        self.assertFalse(ladder(bad, macro=True)["macro_time_refinement_passed"])
        bad = deepcopy(reports)
        bad[1]["passed"] = False
        self.assertFalse(ladder(bad, macro=True)["macro_time_refinement_passed"])
        bad = deepcopy(reports)
        bad[1]["origins"]["native_uuid"] = bad[0]["origins"]["native_review_uuid"]
        with self.assertRaisesRegex(ValueError, "distinct native"):
            ladder(bad, macro=True)
        with self.assertRaisesRegex(ValueError, "three ordered levels"):
            ladder(reports)
