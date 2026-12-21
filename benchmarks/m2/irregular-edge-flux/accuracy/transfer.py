"""Test one flux per polygon against the archived cell fields and Rust diagnostics."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from accuracy import packet_for, references
from identity import chart
from m2b_periodic_geometry import irregular_with_ridges
from m2c_localized_divergence_response import observe
from m2c_localized_refinement import BACKGROUND, B_SCALE, field_values
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require
from m2c_shared_face_map import sha
from m2c_shared_face_spatial import ordered_polygons, polygon_moments, positions
from run_case import originals


HERE = Path(__file__).resolve().parent


def transfer(mesh, flux, uncertainty):
    """Use one normal per polygon. Return the field and the absolute L1 allowance."""
    moment = np.zeros_like(mesh["cell"])
    error = 0.
    for side, shift, sign in (("left", 0., 1.), ("right", mesh["image"], -1.)):
        owner = mesh[side]
        delta = mesh["face"] - (mesh["cell"][owner] + shift)
        np.add.at(moment, owner, delta * (sign * flux[:, None]))
        error += np.linalg.norm(delta, axis=1) @ uncertainty
    return moment / mesh["vol"][:, None], float(error / mesh["vol"].sum())


def controls():
    # The right-hand cell straddles the periodic seam in x.
    mesh = dict(vol=np.array([.5, .5]), left=np.array([0, 1]), right=np.array([1, 0]),
                image=np.array([[0., 0., 0.], [1., 0., 0.]]),
                cell=np.array([[.25, 0., 0.], [.75, 0., 0.]]),
                face=np.array([[.5, 0., 0.], [1., 0., 0.]]))
    field, allowance = transfer(mesh, np.array([4., 4.]), np.array([.125, .125]))
    np.testing.assert_array_equal(field, [[4., 0., 0.], [4., 0., 0.]])
    require(allowance == .125, "absolute error propagation")


def measurement(mesh, covariance, field, target, tag, native=None):
    div, _, receipt = observe(mesh, covariance, dict(mean=BACKGROUND, threads=1), field, tag)
    if native is not None:
        require(abs(div - native).max() <= 1e-12 * B_SCALE, "original Rust operator replay")
    v = mesh["vol"]
    fluctuation = field - BACKGROUND
    mean = float(abs(np.average(fluctuation, weights=v, axis=0)).max()) / B_SCALE
    signed = float(abs(np.average(div[:, 1], weights=v))) / B_SCALE
    require(mean <= 1e-9 and signed <= 1e-12, "mean field or signed face budget")
    rms = np.sqrt(np.average(div**2, weights=v, axis=0))
    scale = np.average(np.linalg.norm(target, axis=1), weights=v)
    error = float(np.average(np.linalg.norm(fluctuation-target, axis=1), weights=v))
    return dict(native=receipt, scaled_mean=mean, scaled_signed=signed,
                scaled_max_bz=float(abs(fluctuation[:, 2]).max() / B_SCALE),
                rms=dict(zip(DIVERGENCES, rms.tolist())), error=error, relative=float(error / scale))


def case(family, n):
    path = HERE / "observed" / f"{family}-n{n}"
    frozen = json.loads((path / "result.json").read_text())
    original, control, ref, truth = originals(family, n)
    mesh, v, groups = irregular_with_ridges(n, positions(n, "seed1"))
    pieces = list(polygon_moments(mesh, ordered_polygons(mesh, v, groups)))
    fan = chart(mesh, pieces)
    powers = tuple(MONOMIALS[family])
    packet, vertices, start = packet_for(mesh, pieces, fan, field_values(mesh, powers, 2),
                                         original["metric_input_sha256"])
    source = path / "flux.bin"
    require(sha256(packet).hexdigest() == frozen["packet"] and sha(source) == frozen["output"]
            and ref["observations_sha256"] == frozen["reference"]
            and original["native_sha256"] == frozen["cubic"], "changed fixture or flux")
    full = np.fromfile(source, dtype="<f8")
    line, bound, surface, _ = references(mesh, fan, vertices, start, powers)
    require(float(abs(line - surface).sum() / (mesh["area"].sum() * B_SCALE))
            == frozen["reference_checks"]["scaled_surface_gap"], "surface replay")
    covariance = np.empty((len(full), 3, 3))
    for ix, _, _, _, tensor in pieces:
        covariance[ix] = tensor
    harmonic = mesh["area"] * (mesh["normal"] @ BACKGROUND)
    uniform, _ = transfer(mesh, harmonic, np.zeros_like(line))
    uniform_gap = float(abs(uniform - BACKGROUND).max() / B_SCALE)
    require(uniform_gap <= 1e-12, "constant vector or periodic chart")
    target = truth["average"]
    original = measurement(mesh, covariance, control["field"], target, "cubic", control["divergence"])
    report = dict(cubic=original, scaled_uniform_gap=uniform_gap, flux=frozen["output"])
    for tag, q, uncertainty in (("edge", full - harmonic, np.zeros_like(line)), ("analytic", line, bound)):
        increment, allowance = transfer(mesh, q, uncertainty)
        row = measurement(mesh, covariance, increment + BACKGROUND, target, tag)
        row["l1_difference"] = row["error"] - original["error"]
        row["difference_allowance"] = float(allowance + 2 * np.average(truth["uncertainty"], weights=mesh["vol"]))
        row["loss"] = bool(row["l1_difference"] > row["difference_allowance"])
        report[tag] = row
    return report


def reduce_reports(directory):
    rows = {name: json.loads((directory / (name + ".json")).read_text())
            for family in MONOMIALS for n in (8, 16) for name in [f"{family}-n{n}"]}
    decreasing = {}
    for family in MONOMIALS:
        coarse, fine = [rows[f"{family}-n{n}"] for n in (8, 16)]
        decreasing[family] = {profile: {op: fine[profile]["rms"][op] < coarse[profile]["rms"][op]
                                       for op in DIVERGENCES} for profile in ("edge", "analytic", "cubic")}
    passed = (all(all(row["edge"].values()) for row in decreasing.values())
              and not any(row["edge"]["loss"] for row in rows.values()))
    return dict(decreasing=decreasing, continue_constant_normal=passed, spatial_acceptance=False, rows=rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--profiles", type=Path)
    cli.add_argument("--family", choices=MONOMIALS)
    cli.add_argument("--n", type=int, choices=(8, 16))
    args = cli.parse_args()
    controls()
    if args.profiles and args.family and args.n:
        out = args.directory.resolve(strict=True) / f"{args.family}-n{args.n}.json"
        binary = args.profiles.resolve(strict=True)
        with TemporaryDirectory() as work:
            os.chdir(work)
            Path("curl-profiles").symlink_to(binary)
            result = case(args.family, args.n)
            with out.open("x") as stream:
                stream.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
    elif not any((args.profiles, args.family, args.n)):
        print(json.dumps(reduce_reports(args.directory), indent=2, allow_nan=False))
    else:
        cli.error("supply all three case arguments or none to review")
