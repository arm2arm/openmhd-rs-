"""Controls for the kinematic compact-field runner, diagnostics and result reader."""

import hashlib
import json
import math
import os
import struct
import tempfile
import unittest
from fractions import Fraction as F
from pathlib import Path
from unittest.mock import patch

import numpy as np
from compact_diagnostics import (
    REGIONS,
    centroid_fields,
    field_statistics,
    ladder_trend,
    level_set,
    magnetic_error,
    validate_faces,
)
from m2c_compact_review import case, native_endpoint, reduce_reviews, trajectory
from m2c_compact_transport import SCHEMA, execute
from m2c_one_box import run_workflow


def native_bytes(rows, steps=2, *, label=b"openmhd-f01-heun-v1"):
    return (
        struct.pack("<Q", len(label))
        + label
        + struct.pack("<QQ7d", len(rows), steps, 1.0, 0.5, 0.5, 0.0, 0.0, 0.0, 0.0)
        + rows.astype("<f8").tobytes()
    )


def file_info(path):
    raw = path.read_bytes()
    return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())


class CompactTransportTests(unittest.TestCase):
    def test_centroid_mask_distinguishes_the_axis_edge_and_adjacent_binary64_points(self):
        p = np.array(
            [
                [F(1, 2), F(1, 2), F(1, 2)],
                [F(4, 5), F(1, 2), F(1, 2)],
                [math.nextafter(0.8, -math.inf), 0.5, 0.5],
                [0.8, 0.5, 0.5],
            ],
            dtype=object,
        )
        a, b, reg = centroid_fields(p, 0, "tube_z")
        self.assertEqual(
            reg.tolist(), [REGIONS[x] for x in ("axis", "surface", "interior", "outside")]
        )
        self.assertTrue(np.isnan(b[:2]).all() and np.isfinite(b[2:]).all())
        self.assertGreater(a[0, 2], a[2, 2])
        self.assertGreater(a[2, 2], 0.0)
        np.testing.assert_array_equal(a[[1, 3]], np.zeros((2, 3)))
        shift = np.array([F(1), F(1, 2), -F(1, 4)], dtype=object)
        for aa, bb in zip(centroid_fields(p[:2] + shift, 1, "tube_z"), (a[:2], b[:2], reg[:2])):
            np.testing.assert_array_equal(aa, bb)

    def test_l1_interval_weights_vector_distances_and_covers_the_endpoints(self):
        b = np.array([[1.0, 2.0, 0.0], [3.0, 0.0, 4.0]])
        lo = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 0.0]])
        hi = np.array([[1.0, 1.0, 0.0], [0.0, 1.0, 0.0]])
        v = np.array([0.25, 0.75])
        bounds = magnetic_error(b, lo, hi, v)
        near = 0.25 + 3.75
        far = 0.5 + 0.75 * math.sqrt(26)
        self.assertLessEqual(bounds[0], near)
        self.assertLess(near - bounds[0], 2e-13)
        self.assertGreaterEqual(bounds[1], far)
        self.assertLess(bounds[1] - far, 2e-13)
        self.assertEqual(magnetic_error(b, b, b, v)[0], 0.0)
        with self.assertRaisesRegex(ValueError, "intervals"):
            magnetic_error(b, hi, lo, v)
        with self.assertRaisesRegex(ValueError, "volumes"):
            magnetic_error(b, lo, hi, np.array([0.25, 0.0]))

    def test_seam_crossing_pair_and_periodic_loop_have_different_winding(self):
        a = np.tile([0.0, 0.0, 1.0], (3, 1))
        v = np.full(3, 1 / 3)
        left = np.array([0, 1, 2])
        right = np.array([1, 2, 0])
        images = np.array([[0, 0, 0], [0, 0, 0], [1, 0, 0]])
        validate_faces(3, left, right, images)
        graph = (left, right, images)
        whole = level_set(a, v, graph, np.array([0.0, 0.0, 1.0]), 0.5)["components"][0]
        self.assertEqual(
            (whole["cells"], whole["winding_rank"], whole["winding_axes"]),
            (3, 1, [True, False, False]),
        )
        a[1] = 0
        piece = level_set(a, v, graph, np.array([0.0, 0.0, 1.0]), 0.5)["components"][0]
        self.assertEqual(
            (piece["cells"], piece["winding_rank"], piece["winding_axes"]),
            (2, 0, [False, False, False]),
        )
        self.assertAlmostEqual(piece["volume"], 2 / 3)

    def test_winding_rank_handles_oblique_and_independent_periodic_cycles(self):
        # One vertex and one periodic edge per translation give explicit fundamental loops.
        a = np.array([[1.0, 0.0, 0.0]])
        v = np.ones(1)
        images = np.array([[1, 1, 0], [-1, 1, 0], [0, 0, 1]])
        for k in (1, 2, 3):
            owner = np.zeros(k, dtype=np.int64)
            validate_faces(1, owner, owner, images[:k])
            args = (a, v, (owner, owner, images[:k]), a[0], 0.5)
            result = level_set(*args)["components"][0]
            self.assertEqual(result["winding_rank"], k)
            self.assertEqual(result["winding_axes"], [True, True, k == 3])
            rev = level_set(a, v, (owner, owner, -images[:k][::-1]), a[0], 0.5)
            self.assertEqual(rev["components"], [result])

    def test_graph_validation_rejects_reverse_duplicates_and_unshifted_self_edges(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            validate_faces(2, np.array([1, 0]), np.array([0, 1]), np.array([[1, 0, 0], [-1, 0, 0]]))
        with self.assertRaisesRegex(ValueError, "self face"):
            validate_faces(1, np.array([0]), np.array([0]), np.zeros((1, 3), dtype=int))
        with self.assertRaisesRegex(ValueError, "endpoints"):
            validate_faces(1, np.array([0]), np.array([1]), np.ones((1, 3), dtype=int))

    def test_energy_extrema_and_half_peak_use_independent_physical_units(self):
        v = np.array([0.25, 0.75])
        a = np.array([[0.001, 0, 0.00020], [0.0, 0.0, 0.00010]])
        b = np.array([[3.0, 4.0, 0.0], [0.0, 0.0, -2.0]])
        g = (np.array([0]), np.array([1]), np.zeros((1, 3), dtype=int))
        s = field_statistics(a, b, v, g, "tube_z")
        self.assertEqual(s["magnetic_energy"], (0.25 * 25 + 0.75 * 4) / 2)
        self.assertEqual(s["magnetic_component_min"], [0.0, 0.0, -2.0])
        self.assertEqual(s["maximum_magnetic_magnitude"], 5.0)
        self.assertEqual(s["maximum_transverse_potential"], 0.001)
        self.assertEqual(s["threshold"], 0.00015)
        self.assertEqual(s["level_set"]["components"][0]["volume"], 0.25)

    def test_sphere_order_uses_the_conservative_ends_of_the_error_intervals(self):
        good = ladder_trend([[0.96, 1.04], [0.24, 0.26], [0.06, 0.065]], "sphere")
        self.assertTrue(good["passed"])
        lo, hi = good["order_interval"]
        self.assertLessEqual(lo, math.log2(0.96 / 0.065) / 2)
        self.assertGreaterEqual(hi, math.log2(1.04 / 0.06) / 2)
        self.assertFalse(ladder_trend([[0.7, 1.3], [0.2, 0.3], [0.05, 0.1]], "sphere")["passed"])
        self.assertFalse(ladder_trend([[0.0, 0.0], [0.0, 0.0], [0.0, 0.0]], "sphere")["passed"])

    def test_tube_requires_both_adjacent_errors_to_be_strictly_separated(self):
        self.assertTrue(ladder_trend([[1.0, 1.1], [0.8, 0.9], [0.5, 0.7]], "tube_x")["passed"])
        r = ladder_trend([[1.0, 1.1], [0.8, 1.0], [0.5, 0.7]], "tube_x")
        self.assertEqual(r["adjacent_errors_strictly_decrease"], [False, True])
        self.assertFalse(r["passed"])
        with self.assertRaisesRegex(ValueError, "interval"):
            ladder_trend([[1, 1], [2, 1], [0, 0]], "tube_z")

    def test_binary_native_endpoint_rejects_trailing_truncated_and_nonfinite_rows(self):
        rows = np.arange(128, dtype=float).reshape(8, 16)
        blob = native_bytes(rows)
        s, tmin, tmax, mean, gauge, got = native_endpoint(blob, 2)
        self.assertEqual((s, tmin, tmax, mean, gauge), (2, 0.5, 0.5, 0.0, [0.0, 0.0, 0.0]))
        np.testing.assert_array_equal(got, rows)
        for bad in (blob + b"x", blob[:-1], b"invalid!" + blob[8:]):
            with self.assertRaisesRegex(ValueError, "native stream"):
                native_endpoint(bad, 2)
        rows[2, 4] = float("nan")
        with self.assertRaisesRegex(ValueError, "finite original"):
            native_endpoint(native_bytes(rows), 2)

    def test_native_endpoint_label_must_match_the_registered_transport(self):
        rows = np.arange(128, dtype=float).reshape(8, 16)
        profile = "low-dissipation-point-v1"
        blob = native_bytes(rows, label=b"openmhd-f01-low-dissipation-point-v1")
        *_, actual = native_endpoint(blob, 2, transport=profile)
        np.testing.assert_array_equal(actual, rows)
        with self.assertRaisesRegex(ValueError, "native stream"):
            native_endpoint(blob, 2)
        with self.assertRaisesRegex(ValueError, "native stream"):
            native_endpoint(native_bytes(rows), 2, transport=profile)
        with self.assertRaisesRegex(ValueError, "unknown one-box transport profile"):
            native_endpoint(blob, 2, transport="unregistered")

    def test_rejected_deforming_endpoint_cannot_commit_time_or_replace_an_accepted_step(self):
        pin = "12" * 32
        report = dict(
            initial_input_sha256=pin, min_dt=0.25, max_dt=0.75, diagnostics={"epoch_attempts": 3}
        )
        a = dict(time=0, input_sha256=pin, response=["ready", "1"])

        def entry(t, target, signal, at, bound):
            return dict(
                input_sha256=pin,
                faces=12,
                max_centroid_site_speed_difference=0.2,
                **{"from": t},
                target=target,
                response=[signal, str(at), str(bound)],
            )

        retry = entry(0, 0.5, "retry", 0, 0.3)
        p = entry(0, 0.25, "at", 0.25, 0.9)
        q = entry(0.25, 1.0, "at", 1.0, 1.0)
        z = dict(command="finish", response=["finished", "2", "1"])
        self.assertEqual(trajectory([a, retry, p, q, z], 2, report, "deforming"), 0.2)
        with self.assertRaisesRegex(ValueError, "retry"):
            trajectory(
                [a, dict(retry, response=["retry", ".5", ".3"]), p, q, z], 2, report, "deforming"
            )
        with self.assertRaisesRegex(ValueError, "deforming stages"):
            trajectory([a, p, q, z], 2, report, "deforming")

    def test_ladder_needs_distinct_executions_one_family_and_passing_comoving_drift(self):
        family = dict(field="tube_z", motion="comoving", mesh="regular")
        rows = [
            dict(
                schema="openmhd-f02-case-review-v1",
                n=n,
                origin="level" + str(n),
                lineage=family,
                complete=True,
                passed=True,
                measurements={
                    "magnetic_l1": [1 / n, 1 / n],
                    "max_discrete_a_change": 0.0,
                    "max_discrete_b_change": 1e-10,
                },
            )
            for n in (8, 16, 32)
        ]
        self.assertTrue(reduce_reviews(rows)["passed"])
        self.assertFalse(reduce_reviews([rows[0], dict(rows[1], passed=False), rows[2]])["passed"])
        excess = dict(
            rows[1], measurements=dict(rows[1]["measurements"], max_discrete_b_change=2e-10)
        )
        self.assertFalse(reduce_reviews([rows[0], excess, rows[2]])["passed"])
        self.assertFalse(
            reduce_reviews([rows[0], dict(rows[1], passed=False, complete=False), rows[2]])[
                "passed"
            ]
        )
        for other in (
            dict(rows[1], lineage=dict(family, field="tube_x")),
            dict(rows[1], lineage=dict(family, transport="low-dissipation-point-v1")),
            dict(rows[1], lineage=dict(family, geometry="single-tessellation-v1")),
            dict(rows[1], origin=rows[0]["origin"]),
        ):
            with self.assertRaisesRegex(ValueError, "three original"):
                reduce_reviews([rows[0], other, rows[2]])

    def test_compact_driver_rejects_imposed_mean_before_native_launch(self):
        sel = dict(benchmark="F02", mean="imposed", field="sphere")
        with patch("m2c_compact_transport.advance") as advance:
            with self.assertRaisesRegex(ValueError, "zero imposed field"):
                execute(sel)
            advance.assert_not_called()

    def test_failed_real_entry_retains_the_native_artifact_and_cannot_pass_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            uid = "5fb89035-8322-4949-b156-cf5adbe2ccb4"
            parent = "2fb48bd4-fdf8-4c72-8a18-b69fd5a19fb2"

            def write(k, obj):
                (d / k).write_text(json.dumps(obj, sort_keys=True))

            (d / "solver.gz").write_bytes(b"unused bytes")
            (d / "reana.yaml").write_text("fixture")
            s = dict(
                benchmark="F02",
                n=8,
                mesh="regular",
                field="sphere",
                motion="fixed",
                mean="zero",
                threads=2,
                inputs={"solver.gz": file_info(d / "solver.gz")["sha256"]},
                binary_parts=["solver.gz"],
                binary_sha256="32" * 32,
                source="ab" * 20,
                protocol="cd" * 20,
                parent=parent,
            )
            write("selection.json", s)

            def interrupted(_):
                Path("native.bin").write_bytes(b"partial native output")
                raise ValueError("interrupted before the endpoint")

            cwd = Path.cwd()
            try:
                os.chdir(d)
                run_workflow(interrupted, SCHEMA, ("native.bin",))
            finally:
                os.chdir(cwd)
            report = json.loads((d / "result.json").read_bytes())
            self.assertFalse(report["complete"])
            self.assertFalse(report["passed"])
            self.assertEqual(
                report["artifacts"]["native.bin"], file_info(d / "native.bin")["sha256"]
            )
            name = "diagnostic-test.1"
            write("terminal.json", dict(id=uid, workflow=name, version=1, status="finished"))
            write(
                "inputs.json",
                dict(
                    uuid=uid,
                    files={
                        k: file_info(d / k) for k in ("selection.json", "solver.gz", "reana.yaml")
                    },
                ),
            )
            write(
                "service.json",
                dict(
                    uuid=uid,
                    workflow=name,
                    spec=file_info(d / "reana.yaml")["sha256"],
                    inputs=file_info(d / "inputs.json")["sha256"],
                    outputs={k: file_info(d / k) for k in ("result.json", *report["artifacts"])},
                ),
            )
            result = case(d)
            self.assertFalse(result["passed"])
            self.assertEqual(result["error"], "ValueError")
            (d / "native.bin").write_bytes(b"replacement")
            with self.assertRaisesRegex(ValueError, "original output"):
                case(d)
