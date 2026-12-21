"""Run one original-data static curl comparison or reproduce its numerical report."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from m2b_o02 import SCALE, analytical, face_divergence
from m2c_localized_refinement import BACKGROUND, B_SCALE, field_values
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require
from m2c_shared_face_map import Stream, sha
from m2c_shared_face_spatial import encode_fields, volume_reference
from oblique_wave import AMPLITUDE, GUIDE
from reference import cube_prediction, extensions, polygons, wave_data
from run_case import originals


FAMILIES = ("xy", "xyz", "cube", "wave", "o02")


def native(directory, source, application, packet, n):
    path = directory / (application + ".bin")
    if source is not None:
        with TemporaryDirectory() as work:
            input_path = Path(work) / "input.bin"
            input_path.write_bytes(packet)
            if application == "quintic":
                command = [source / "quintic", input_path, path, str(n), "2"]
            else:
                command = [source / "curl-profiles", input_path, path, "2", "shared", "cubic-compact-metric"]
            subprocess.run(command, check=True, timeout=1650)
    reader = Stream(path)
    receipt = dict(input=sha256(packet).hexdigest(), output=sha(path))
    if application == "cubic":
        require((reader.label(), reader.label(), reader.label(), reader.count()) ==
                ("periodic-shared-face-cubic-curl-v1", "cubic-compact-metric",
                 "a-point-b-cell-average-v1", n**3), "cubic header")
    else:
        count = reader.count()
        residual = float(reader.array(1)[0])
        require(count <= 80 and 0 <= residual <= 5e-13, "spline collocation")
        receipt.update(corrections=count, residual=residual)
    values = reader.array(n**3*6).reshape(-1, 6)
    require(np.isfinite(values).all(), "nonfinite native records")
    return reader, values, receipt


def stokes(mesh, trace, field, mean, scale):
    area = mesh["area"][:, None] * mesh["normal"]
    exchange = np.cross(area, trace)
    integrated = np.zeros_like(field)
    np.add.at(integrated, mesh["left"], exchange)
    np.add.at(integrated, mesh["right"], -exchange)
    replay = integrated / mesh["vol"][:, None] + mean
    gap = float(abs(replay - field).max() / scale)
    signed = float(abs(integrated.sum(axis=0)).max() / scale)
    require(max(gap, signed) <= 1e-12, "Stokes replay or signed budget")
    return dict(scaled_gap=gap, scaled_pairing=signed)


def metrics(mesh, rows, target, mean, scale):
    volume = mesh["vol"]
    b = rows[:, :3]
    div = rows[:, 3:]
    error = float(np.average(np.linalg.norm((b - mean) - target, axis=1), weights=volume))
    relative = error / float(np.average(np.linalg.norm(target, axis=1), weights=volume))
    rms = np.sqrt(np.average(div**2, weights=volume, axis=0))
    arithmetic = float(abs(face_divergence(mesh, b) - div[:, 1]).max() / scale)
    signed = float(abs(np.average(div[:, 1:], weights=volume, axis=0)).max() / scale)
    drift = float(abs(np.average(b - mean, weights=volume, axis=0)).max() / scale)
    require(arithmetic <= 1e-12 and signed <= 1e-12 and drift <= 1e-9, "field mean or divergence")
    return dict(physical_l1=error, scaled_l1=error / scale, relative_l1=relative,
                rms=dict(zip(DIVERGENCES, rms.tolist())), scaled_arithmetic=arithmetic,
                scaled_mean=drift, scaled_signed=signed)


def measure(directory, family, n, source=None):
    domain = "regular" if family == "cube" else "seed1"
    mesh, groups = polygons(n, domain)
    cov, rings, third = extensions(mesh, groups)
    if family in MONOMIALS:
        mean, scale = BACKGROUND, B_SCALE
        samples = field_values(mesh, tuple(MONOMIALS[family]), 2)
    elif family in ("wave", "cube"):
        mean, scale = GUIDE, AMPLITUDE
        samples, target, budget = wave_data(mesh, groups)
    else:
        mean, scale = BACKGROUND, SCALE
        samples = analytical(mesh["cell"])[0]
    packet = encode_fields(mesh, samples, mean, cov)
    qstream, candidate, qlog = native(directory, source, "quintic", packet + rings, n)
    cstream, control, clog = native(directory, source, "cubic", packet + third, n)
    trace = qstream.array(3*len(mesh["area"])).reshape(-1, 3)
    require(not qstream.reader.read(1) and not cstream.reader.read(1), "trailing native records")
    qlog["stokes"] = stokes(mesh, trace, candidate[:, :3], mean, scale)
    digest = sha256(packet).hexdigest()
    if family in MONOMIALS:
        original, cubic, reference, truth = originals(family, n)
        require(digest == original["metric_input_sha256"]
                and sha256(third).hexdigest() == original["third_moment_input_sha256"]
                and np.array_equal(control[:, :3], cubic["field"])
                and np.array_equal(control[:, 3:], cubic["divergence"])
                and np.array_equal(mesh["vol"], truth["volume"]), "original cubic response")
        clog["archived_reference"] = reference["observations_sha256"]
        target = truth["average"]
        budget = float(np.average(truth["uncertainty"], weights=mesh["vol"]))
        max_bound = reference["reference_uncertainty"]
        require(np.all(candidate[:, 2] == mean[2]), "spurious axial field")
    elif family == "o02":
        covariance, target, bound, difference = volume_reference(mesh, n, domain)
        require(np.array_equal(cov, covariance), "O02 reference polygons")
        max_bound = bound + difference
        budget = max_bound * scale
    else:
        max_bound = budget / scale
        if family == "cube":
            oracle = cube_prediction(mesh, n) + GUIDE
            gap = float(abs(candidate[:, :3] - oracle).max())
            require(gap <= 2e-11, "analytic cardinal symbol")
            qlog["cube_gap"] = gap
    require(0 <= max_bound <= 1e-5, "analytic volume uncertainty")
    qlog.update(metrics(mesh, candidate, target, mean, scale))
    clog.update(metrics(mesh, control, target, mean, scale))
    return dict(n=n, family=family, mesh=domain, cells=len(samples), faces=len(mesh["area"]),
                metric=digest, scaled_reference_bound=max_bound, quintic=qlog, cubic=clog,
                difference_allowance=2*budget, loss=qlog["physical_l1"] > clog["physical_l1"] + 2*budget)


def single(root, family, n, source=None):
    path = root / f"{family}-n{n}"
    if source is not None:
        path.mkdir()
    data = measure(path, family, n, source)
    receipt = path / "result.json"
    if source is not None:
        receipt.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    else:
        require(json.loads(receipt.read_bytes()) == data, "changed measurements")
    return data


def assess(rows):
    require([r["n"] for r in rows] in ([8, 16], [8, 16, 32])
            and len({r["family"] for r in rows}) == 1, "ladder")
    q = [r["quintic"] for r in rows]
    trends = [{op: b["rms"][op] < a["rms"][op] for op in DIVERGENCES} for a,b in zip(q, q[1:])]
    release = all(trends[0].values()) and not any(r["loss"] for r in rows[:2])
    report = dict(release_32=release, raw_decreasing=trends,
                  candidate_errors=[r["physical_l1"] for r in q],
                  cubic_errors=[r["cubic"]["physical_l1"] for r in rows])
    if len(rows) == 3:
        require(release, "held 32 case")
        order = float(np.log2(q[0]["physical_l1"] / q[-1]["physical_l1"]) / 2)
        report.update(order=order, ladder_passed=all(trends[1].values()) and order >= 1.8
                      and q[-1]["relative_l1"] <= .1)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument("--family", choices=FAMILIES)
    cli.add_argument("--n", type=int, choices=(8, 16, 32))
    cli.add_argument("--programs", type=Path)
    args = cli.parse_args()
    if args.family and args.n:
        if args.n == 32:
            earlier = [single(args.out, args.family, k) for k in (8, 16)]
            require(assess(earlier)["release_32"], "failed initial ladder")
        report = single(args.out, args.family, args.n, args.programs)
    elif not any((args.family, args.n, args.programs)):
        report = {}
        for family in FAMILIES:
            levels = [single(args.out, family, k) for k in (8, 16)]
            if (args.out / (family + "-n32")).exists():
                require(assess(levels)["release_32"], "unexpected held level")
                levels.append(single(args.out, family, 32))
            report[family] = assess(levels)
    else:
        cli.error("specify family and n together or neither for a full replay")
    print(json.dumps(report, indent=2, allow_nan=False))
