"""Drive the native characteristic F02 pilot through consecutive periodic mesh epochs."""
from dataclasses import dataclass
from fractions import Fraction
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess

import numpy as np
from scipy.spatial import cKDTree

from m2b_periodic_geometry import cartesian, irregular_with_ridges
from m2c_compact_mesh import cartesian_fans
from m2c_compact_transport import execute as measure_crossing
from m2c_one_box import (
    FLOW, MEANS, MESHES, MOTIONS, Crossing, centroid_rates, check, native_step_report,
    positions, run_workflow, send, shear_velocity,
)
from m2c_shared_face_map import Stream, sha
from m2c_shared_face_spatial import encode_fields, ordered_polygons, polygon_moments


SCHEMA = "openmhd-f02-characteristic-cellwise-v1"
SAMPLES = 48


def owner_stencils(centers):
    points = np.mod(centers, 1.)
    tree = cKDTree(points, boxsize=1.)
    distances, index = tree.query(points, k=SAMPLES+1, workers=1)
    check(np.all(distances[:, -1] < .5), "unambiguous nearest periodic image")
    selected = index[:, :SAMPLES].copy()
    padding = 8*np.finfo(float).eps
    for cell in np.flatnonzero(distances[:, -1]-distances[:, -2] <= padding):
        radius = math.nextafter(float(distances[cell, -1])+padding, math.inf)
        candidates = np.asarray(tree.query_ball_point(points[cell], radius), dtype=np.int64)
        delta = points[candidates]-points[cell]
        delta -= np.rint(delta)
        order = np.lexsort((candidates, np.sum(delta*delta, axis=1)))
        selected[cell] = candidates[order[:SAMPLES]]
    return np.sort(selected, axis=1).astype("<u8")


@dataclass
class Geometry:
    mesh: dict
    cubic: bool
    covariance: np.ndarray
    fans: list
    rates: np.ndarray


def geometry(n, family, motion, initial, velocity, time):
    moved = motion == "deforming" and time > 0
    points = initial + (time*velocity if moved else 0)
    cubic = family == "regular" and not moved
    padding = 4 if moved else 2
    if cubic:
        mesh = cartesian(n, points)
        polygons = cartesian_fans(n, mesh)
    else:
        mesh, vertices, groups = irregular_with_ridges(n, points, padding)
        polygons = ordered_polygons(mesh, vertices, groups)
    mesh["periodic_padding"] = padding
    covariance = np.empty((len(mesh["area"]), 3, 3))
    fans = [None]*len(covariance)
    for indices, d, _, _, cov in polygon_moments(mesh, polygons):
        covariance[indices] = cov
        for i, row in zip(indices, d):
            check(fans[i] is None, "one ordered fan per shared face")
            fans[i] = row
    check(all(fan is not None for fan in fans), "complete polygon inventory")
    rates = centroid_rates(mesh, covariance, velocity) if motion == "deforming" else velocity
    return Geometry(mesh, cubic, covariance, fans, rates)


def frame(tag, n, start, end, geom, values, mean):
    metric = encode_fields(geom.mesh, values, mean, geom.covariance)
    header = struct.pack("<8s2dQ", tag, start, end, n)
    fans = [struct.pack("<Q", len(polygon))+np.asarray(polygon, dtype="<f8").tobytes() for polygon in geom.fans]
    return b"".join([header, metric[16:], owner_stencils(geom.mesh["cell"]).tobytes(), *fans])


def install_binary(selection):
    for path, digest in selection["inputs"].items():
        check(sha(path) == digest, "changed characteristic workflow input " + path)
    data = gzip.decompress(Path("m2c-characteristic-box.gz").read_bytes())
    check(hashlib.sha256(data).hexdigest() == selection["binary_sha256"], "verified characteristic executable")
    exe = Path("characteristic-box")
    exe.write_bytes(data)
    exe.chmod(0o700)
    return exe.resolve()


def initial_frame(n, geom, a, mean, reference_velocity):
    return (frame(b"M2CSCIN1", n, 0., 0., geom, a, mean)
            + FLOW.astype("<f8").tobytes() + np.asarray(reference_velocity, dtype="<f8").tobytes())


def states_from_output(n, steps, target):
    actual = Stream("native.bin")
    check(actual.label() == SCHEMA and actual.count() == n**3 and actual.count() == steps,
          "characteristic endpoint schema and owner count")
    clock, dt_min, dt_max, mean_error = actual.array(4)
    gauge = actual.array(3)
    rows = actual.array(16*n**3).reshape(-1, 16)
    check(not actual.reader.read(1) and np.isfinite(rows).all() and np.isfinite(gauge).all()
          and clock == target and 0 < dt_min <= dt_max and 0 <= mean_error <= 1e-10,
          "actual complete characteristic endpoint")
    return rows, gauge, clock, dt_min, dt_max, mean_error


def advance(selection, initial_potential):
    n, family, motion = (selection[k] for k in ("n", "mesh", "motion"))
    steps = selection["steps"]
    duration = Fraction(selection.get("duration", "1"))
    check(selection["transport"] == SCHEMA and n in (8, 16, 32) and family in MESHES
          and motion in MOTIONS and selection["threads"] == 2 and type(steps) is int
          and steps > 0 and 0 < duration <= 1, "declared characteristic selection")
    mean = MEANS[selection["mean"]]
    reference = np.asarray(selection.get("reference_velocity", FLOW), dtype=np.float64)
    check(reference.shape == (3,) and np.isfinite(reference).all(), "uniform reference velocity")
    exe = install_binary(selection)
    points = positions(n, family)
    velocity = (shear_velocity(points) if motion == "deforming"
                else np.broadcast_to(FLOW if motion == "comoving" else np.zeros(3), points.shape))
    geom = geometry(n, family, motion, points, velocity, 0.)
    a0 = np.asarray(initial_potential(geom.mesh["cell"]), dtype=np.float64)
    check(a0.shape == points.shape and np.isfinite(a0).all(), "finite initial potential")
    initial_centroids, initial_volumes = geom.mesh["cell"], geom.mesh["vol"]
    initial_faces = tuple(geom.mesh[k] for k in ("left", "right", "image"))
    max_cdist = float(np.max(np.abs(geom.rates-velocity)))
    body = initial_frame(n, geom, a0, mean, reference)
    Path("initial.bin").write_bytes(body)
    initial_sha = hashlib.sha256(body).hexdigest()
    del body
    shift = np.zeros(3)
    previous = 0.
    with Path("native.stderr").open("w") as err, Path("trajectory.jsonl").open("w") as journal:
        proc = subprocess.Popen([str(exe), "initial.bin", "native.bin", str(selection["threads"])],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, text=True, bufsize=1)
        try:
            def log(entry):
                journal.write(json.dumps(entry, sort_keys=True, allow_nan=False)+"\n")
                journal.flush()

            ready = native_step_report(proc)
            check(len(ready) == 4 and ready[0] == "ready" and 0 <= int(ready[1]) <= 80
                  and math.isfinite(float(ready[2])) and 0 <= float(ready[3]) <= 1e-10, "native initial receipt")
            log(dict(time=0., input_sha256=initial_sha, response=ready, faces=len(geom.fans)))
            for i in range(1, steps+1):
                target = float(i*duration/steps)
                if motion == "deforming":
                    geom = geometry(n, family, motion, points, velocity, target)
                    payload = frame(b"M2CSCEN1", n, previous, target, geom, np.zeros_like(a0), mean)
                    digest = hashlib.sha256(payload).hexdigest()
                    Path("epoch.tmp").write_bytes(payload)
                    os.replace("epoch.tmp", "epoch.bin")
                    del payload
                    command = "end " + format(target, ".17g")
                else:
                    shift = target*FLOW if motion == "comoving" else np.zeros(3)
                    digest = initial_sha
                    command = "reuse " + " ".join(format(x, ".17g") for x in (target, *shift))
                response = send(proc, command)
                check(len(response) == 3 and response[0] == "at" and float(response[1]) == target
                      and 0 <= float(response[2]) <= 1e-10, "accepted characteristic epoch")
                max_cdist = max(max_cdist, float(np.max(np.abs(geom.rates-velocity))))
                log(dict(previous=previous, target=target, input_sha256=digest, response=response,
                         faces=len(geom.fans), chart_shift=shift.tolist(), command=command))
                previous = target
            response = send(proc, "finish " + format(previous, ".17g"))
            check(len(response) == 3 and response[0] == "finished"
                  and int(response[1]) == steps and float(response[2]) == previous,
                  "native completion receipt")
            log(dict(command="finish", response=response))
            proc.stdin.close()
            check(proc.wait(timeout=30) == 0, "native characteristic return code")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()
            if not proc.stdin.closed:
                proc.stdin.close()
    rows, gauge, clock, dt_min, dt_max, mean_error = states_from_output(n, steps, float(duration))
    check(np.array_equal(rows[:, :3], geom.mesh["cell"]+shift)
          and np.array_equal(rows[:, 3], geom.mesh["vol"]), "captured world geometry on final native epoch")
    diagnostics = dict(native_steps=steps, initial_fit_iterations=int(ready[1]),
                       initial_fit_residual=float(ready[2]), geometry_epochs=1+steps if motion=="deforming" else 1)
    return Crossing(geom.mesh, geom.cubic, points, initial_centroids, initial_volumes, initial_faces,
                    a0, rows, gauge, clock, dt_min, dt_max, mean_error, max_cdist, diagnostics, initial_sha)


def execute(selection):
    check(Fraction(selection.get("duration", "1")) == 1 and selection["mean"] == "zero",
          "a physical F02 selection crosses the box with the zero harmonic field")
    return dict(measure_crossing(selection, advance_case=advance), schema=SCHEMA)


if __name__ == "__main__":
    run_workflow(execute, SCHEMA, ("native.bin",))
