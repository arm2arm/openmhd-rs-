"""Reproduce the observed geometry and physical stats of a staged characteristic case."""
import argparse
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from compact_diagnostics import centroid_fields, measure
from m2c_characteristic_box import SCHEMA, frame, geometry, initial_frame
from m2c_compact_mesh import cell_fields
from m2c_compact_review import numerical_match
from m2c_one_box import FLOW, check, positions, shear_velocity
from m2c_shared_face_map import Stream, sha


def read(path):
    return json.loads(path.read_bytes())


def endpoint(path, n, steps):
    stream = Stream(path)
    check(stream.label() == SCHEMA and stream.count() == n**3 and stream.count() == steps,
          "characteristic native schema, cell and step counts")
    clock = stream.array(4)
    gauge = stream.array(3)
    rows = stream.array(16*n**3).reshape(-1, 16)
    check(clock[0] == 1 and np.isfinite(clock).all() and np.array_equal(gauge, np.zeros(3))
          and np.isfinite(rows).all() and not stream.reader.read(1), "complete finite F02 endpoint")
    return clock, rows


def reproduce_trajectory(path, selection, raw, report):
    n, family, motion, steps = (selection[k] for k in ("n", "mesh", "motion", "steps"))
    points = positions(n, family)
    check(np.array_equal(raw["initial_sites"], points), "same registered generator words")
    mean = np.zeros(3)
    velocity = (shear_velocity(points) if motion == "deforming"
                else np.broadcast_to(FLOW if motion == "comoving" else mean, points.shape))
    geom = geometry(n, family, motion, points, velocity, 0.)
    a0, b0, tags = centroid_fields(geom.mesh["cell"], 0, selection["field"])
    check(np.array_equal(geom.mesh["cell"], raw["initial_centroids"])
          and np.array_equal(geom.mesh["vol"], raw["initial_volumes"])
          and np.array_equal(a0, raw["initial_a"])
          and np.array_equal(b0, raw["initial_point_reference_b"], equal_nan=True)
          and np.array_equal(tags, raw["initial_point_region"]), "original point samples and masks")
    check(all(np.array_equal(geom.mesh[k], raw["initial_face_"+k]) for k in ("left", "right", "image")),
          "original shared-face inventory")
    entries = [json.loads(line) for line in path.read_bytes().splitlines()]
    check(len(entries) == steps+2, "one actual receipt per accepted epoch")
    initial = hashlib.sha256(initial_frame(n, geom, a0, mean, FLOW)).hexdigest()
    lead = entries[0]
    ready = lead["response"]
    check(lead["time"] == 0 and lead["faces"] == len(geom.fans)
          and lead["input_sha256"] == report["initial_input_sha256"] == initial
          and len(ready) == 4 and ready[0] == "ready"
          and int(ready[1]) == report["diagnostics"]["initial_fit_iterations"]
          and float(ready[2]) == report["diagnostics"]["initial_fit_residual"], "exact native startup")
    mean_samples = [float(ready[3])]
    steps_taken = []
    current = 0.
    shift = np.zeros(3)
    for i, entry in enumerate(entries[1:-1], 1):
        target = float(Fraction(i, steps))
        if motion == "deforming":
            geom = geometry(n, family, motion, points, velocity, target)
            body = frame(b"M2CSCEN1", n, current, target, geom, np.zeros_like(a0), mean)
            digest = hashlib.sha256(body).hexdigest()
            command = "end " + format(target, ".17g")
        else:
            shift = target*FLOW if motion == "comoving" else mean
            digest = initial
            command = "reuse " + " ".join(format(x, ".17g") for x in (target, *shift))
        response = entry["response"]
        check(entry["previous"] == current and entry["target"] == target
              and entry["command"] == command and entry["input_sha256"] == digest
              and entry["chart_shift"] == shift.tolist() and entry["faces"] == len(geom.fans)
              and len(response) == 3 and response[0] == "at" and float(response[1]) == target,
              "bound accepted epoch and reproduced polygon data")
        mean_samples.append(float(response[2]))
        steps_taken.append(target-current)
        current = target
    response = entries[-1]["response"]
    check(entries[-1]["command"] == "finish" and len(response) == 3 and response[0] == "finished"
          and int(response[1]) == steps and float(response[2]) == current == 1
          and all(math.isfinite(x) and 0 <= x <= 1e-10 for x in mean_samples), "actual completion and periodic mean")
    return geom, shift, [current, min(steps_taken), max(steps_taken), max(mean_samples)]


def review(root):
    selection = read(root/"selection.json")
    terminal, service, inputs = [read(root/name) for name in ("terminal.json", "service.json", "inputs.json")]
    report = read(root/"result.json")
    check(terminal["status"] == "finished" and terminal["version"] == 1
          and terminal["id"] == service["uuid"] == inputs["uuid"]
          and terminal["workflow"] == service["workflow"]
          and service["inputs"] == sha(root/"inputs.json")
          and service["spec"] == inputs["files"]["reana.yaml"]["sha256"] == sha(root/"reana.yaml")
          and inputs["files"]["selection.json"]["sha256"] == sha(root/"selection.json")
          and all(inputs["files"][name]["sha256"] == pin for name, pin in selection["inputs"].items())
          and report["schema"] == selection["transport"] == SCHEMA and report["selection"] == selection
          and report["passed"] is True and report["complete"] is True and selection["mean"] == "zero",
          "original executed staged case")
    check(set(service["outputs"]) == set(report["artifacts"]) | {"result.json"}, "exact original artifact catalog")
    for name, pin in service["outputs"].items():
        path = root/name
        check({"bytes": path.stat().st_size, "sha256": sha(path)} == pin
              and (name == "result.json" or pin["sha256"] == report["artifacts"][name]), "original " + name)
    n, steps = selection["n"], selection["steps"]
    clock, rows = endpoint(root/"native.bin", n, steps)
    with np.load(root/"observations.npz", allow_pickle=False) as data:
        raw = {name: data[name] for name in data.files}
    for name, values in (
        ("centroid", rows[:, :3]), ("volumes", rows[:, 3]), ("potential", rows[:, 4:7]),
        ("initial_discrete_b", rows[:, 7:10]), ("magnetic", rows[:, 10:13]),
        ("dimensional_divergence", rows[:, 13:16]),
    ):
        check(np.array_equal(raw[name], values), "same original native field " + name)
    geom, shift, observed_clock = reproduce_trajectory(root/"trajectory.jsonl", selection, raw, report)
    check(np.array_equal(observed_clock, clock)
          and report["steps"] == steps
          and [report[k] for k in ("time", "min_dt", "max_dt", "max_stage_mean_error")] == observed_clock
          and np.array_equal(geom.mesh["cell"]+shift, raw["centroid"])
          and np.array_equal(geom.mesh["vol"], raw["volumes"])
          and all(np.array_equal(geom.mesh[k], raw["final_face_"+k]) for k in ("left", "right", "image")),
          "same native trajectory, output chart and owner incidences")
    lo, hi, reference = cell_fields(n, geom.mesh, geom.cubic, selection["field"], 1, shift)
    a, b, region = centroid_fields(raw["centroid"], 1, selection["field"])
    check(np.array_equal(a, raw["point_reference_a"])
          and np.array_equal(b, raw["point_reference_b"], equal_nan=True)
          and np.array_equal(region, raw["point_region"])
          and np.array_equal(lo, raw["volume_reference_lower"])
          and np.array_equal(hi, raw["volume_reference_upper"])
          and reference == report["reference"], "same independent analytic targets on actual cells")
    stats = measure(raw, selection["field"])
    check(numerical_match(stats, report["measurements"]) and all(report["checks"].values()),
          "independently reproduced physical stats")
    return dict(schema="openmhd-f02-characteristic-review-v1", original=terminal["id"], selection=selection,
                stages=steps, measurements=stats, reference=reference, passed=True, f02_qualified=False)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("original", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    args.output.write_text(json.dumps(review(args.original), sort_keys=True, allow_nan=False)+"\n")
