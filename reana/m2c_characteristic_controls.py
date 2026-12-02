"""Independent stage checks for the native characteristic crossing."""
from fractions import Fraction
import json
from pathlib import Path
import subprocess

import numpy as np

from compact_diagnostics import centroid_fields
from m2c_characteristic_box import SCHEMA, advance, frame, geometry, initial_frame, install_binary
from m2c_one_box import FLOW, MEANS, check, positions, run_workflow


CONTROL = "openmhd-f02-characteristic-control-v1"


def harmonic(selection):
    a = np.array([.25, -.5, .125])
    crossing = advance(selection, lambda centers: np.broadcast_to(a, centers.shape))
    clock = crossing.clock
    imposed = MEANS[selection["mean"]]
    reference = np.asarray(selection["reference_velocity"])
    expected_a = a + clock*np.cross(FLOW-reference, imposed)
    expected_gauge = clock*np.cross(reference, imposed)
    checks = {
        "potential_residual": float(np.max(np.abs(crossing.rows[:, 4:7]-expected_a))),
        "harmonic_field_residual": float(np.max(np.abs(crossing.rows[:, 10:13]-imposed))),
        "gauge_residual": float(np.max(np.abs(crossing.gauge-expected_gauge))),
        "independent_divergence_max": float(np.max(np.abs(crossing.rows[:, 13:16]))),
    }
    check(selection["transport"] == SCHEMA and crossing.diagnostics["geometry_epochs"] == selection["steps"]+1
          and crossing.max_centroid_site_speed_difference > 0
          and checks["potential_residual"] <= 2e-12 and checks["harmonic_field_residual"] <= 2e-12
          and checks["gauge_residual"] <= 2e-15 and checks["independent_divergence_max"] <= 2e-11,
          "independent harmonic-source and gauge integration")
    return dict(checks, time=clock, stage_mean_error=crossing.max_mean_error)


def stale(selection):
    n = selection["n"]
    exe = install_binary(selection)
    points = positions(n, "regular")
    zero = np.zeros_like(points)
    mean = MEANS["zero"]
    geom = geometry(n, "regular", "fixed", points, zero, 0.)
    a = np.broadcast_to([.25, -.5, .125], points.shape)
    Path("initial.bin").write_bytes(initial_frame(n, geom, a, mean, FLOW))
    Path("epoch.bin").write_bytes(frame(b"M2CSCEN1", n, 0., .4, geom, zero, mean))
    child = subprocess.run([str(exe), "initial.bin", "native.bin", str(selection["threads"])],
                           input="reuse 0.2 0 0 0\nend 0.4\n", capture_output=True, text=True, timeout=600)
    Path("native.stderr").write_text(child.stderr)
    receipts = [line.split() for line in child.stdout.splitlines()]
    Path("trajectory.jsonl").write_text("".join(json.dumps(line)+"\n" for line in receipts))
    check(len(receipts) == 2 and receipts[0][0] == "ready" and receipts[1][0] == "at"
          and float(receipts[1][1]) == .2 and child.returncode != 0
          and "wrong characteristic epoch schema or time binding" in child.stderr
          and not Path("native.bin").exists(), "stale source time rejected after one accepted epoch")
    return dict(native_returncode=child.returncode, accepted_time=.2, next_frame_time=.4)


def parity(selection):
    crossing = advance(selection, lambda centers: centroid_fields(centers, 0, "sphere")[0])
    with np.load("reference-fractional.npz", allow_pickle=False) as fractional:
        check(np.array_equal(crossing.rows[:, :3], fractional["centroid"])
              and np.array_equal(crossing.rows[:, 3], fractional["volume"]),
              "same captured reference geometry")
        potential_error = float(np.max(np.abs(crossing.rows[:, 4:7]-fractional["potential"])))
    with np.load("reference-cellwise.npz", allow_pickle=False) as cubic:
        magnetic_error = float(np.max(np.abs(crossing.rows[:, 10:13]-cubic["magnetic"])))
        div_error = float(np.max(np.abs(crossing.rows[:, 14]-cubic["face_mean_divergence"])))
    check(crossing.clock == float(Fraction("3/5")) and potential_error <= 2e-13
          and magnetic_error <= 5e-12 and div_error <= 1e-10,
          "native and independently measured spline and cellwise face fields")
    return dict(potential_residual=potential_error, magnetic_residual=magnetic_error,
                face_mean_divergence_residual=div_error, stage_mean_error=crossing.max_mean_error)


def execute(selection):
    result = {"harmonic": harmonic, "stale": stale, "parity": parity}[selection["control"]](selection)
    return dict(schema=CONTROL, selection=selection, complete=True, passed=True, measurements=result)


if __name__ == "__main__":
    run_workflow(execute, CONTROL, ("native.bin",))
