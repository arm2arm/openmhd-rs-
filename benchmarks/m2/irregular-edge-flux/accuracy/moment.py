"""Cross-check cell means from first normal moments against the blended Stokes sum."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy.spatial import cKDTree

from accuracy import packet_for
from audit import HERE as AUDIT, supports
from identity import chart
from integrals import segment_rule
from m2b_periodic_geometry import irregular_with_ridges
from m2c_localized_refinement import BACKGROUND, B_SCALE, field_values
from m2c_polynomial_reference import POLYNOMIAL_RULE
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require
from m2c_shared_face_map import sha
from m2c_shared_face_spatial import encode_fields, ordered_polygons, polygon_moments, positions
from moments import CUBIC_AXES
from run_case import magnetic, originals
from transfer import HERE, measurement, transfer


class Blend:
    def __init__(self, centers, radius, coefficients):
        self.centers = centers
        self.radius = radius
        self.coefficients = coefficients
        self.tree = cKDTree(centers % 1., boxsize=1.)

    def block(self, x):
        neighbors = self.tree.query_ball_point(x % 1., self.radius.max(), return_sorted=True)
        donor = np.concatenate(neighbors).astype(np.int64)
        target = np.repeat(np.arange(len(x)), list(map(len, neighbors)))
        d = x[target] - self.centers[donor]
        d -= np.rint(d)
        q = np.einsum("ni,ni->n", d, d) / self.radius[donor]**2
        keep = q < 1.
        t, d = target[keep], d[keep].T
        w = (1. - q[keep])**4
        mass = np.bincount(t, weights=w, minlength=len(x))
        require((mass > 0).all(), "empty blended support")
        c = self.coefficients[donor[keep]].T
        a = c[0] + np.einsum("ij,ij->j", d, c[1:4] + .5*d*c[4:7])
        a += d[0]*(d[1]*c[7] + d[2]*c[8]) + d[1]*d[2]*c[9]
        for j, (u, v, k) in enumerate(CUBIC_AXES.T, start=10):
            a += d[u]*d[v]*d[k]*c[j]
        return np.bincount(t, weights=w*a) / mass

    def __call__(self, x):
        points = x.reshape(-1, 3)
        return np.concatenate([self.block(points[j:j+1024])
                               for j in range(0, len(points), 1024)]).reshape(x.shape[:-1])


def lines(blend, a, b):
    d = b - a
    d -= np.rint(d)
    require(abs(d).max() < .5, "ambiguous edge")
    nodes, w = segment_rule(4)
    t = nodes[:, 1]
    values = blend(a[:, None] + t[:, None] * d[:, None])
    return (values @ w) * d[:, 2], ((values @ (t*w))*d[:, 2])[:, None] * d


def controls():
    coefficients = np.zeros((1, 20))
    coefficients[0, -1] = 1.
    blend = Blend(np.zeros((1, 3)), np.array([.4]), coefficients)
    a, b = np.array([[0., 0., .875]]), np.array([[0., 0., .25]])
    # Integrate z^3 and (z-z_start)z^3 through the seam.
    q, first = lines(blend, a, b)
    reverse, opposite = lines(blend, b, a)
    exact = (.25**4 - .125**4)/4
    require(abs(q[0] - exact) < 1e-16 and abs(reverse[0] + exact) < 1e-16, "cubic seam")
    require(abs(first[0, 2] - ((.25**5 + .125**5)/5 + .125*exact)) < 1e-16
            and abs(first[0, 2] + opposite[0, 2] - .375*exact) < 1e-16, "edge moment")
    bary, weight = POLYNOMIAL_RULE
    require(abs((bary[:, 1]**3) @ weight - .1) < 1e-15, "triangle cubic")


def moments(mesh, fan, vertices, start, blend):
    face = fan["face"]
    end = start[fan["end"]]
    keys = np.sort(np.column_stack((start, end)), axis=1)
    pairs, inverse = np.unique(keys, axis=0, return_inverse=True)
    q, first = lines(blend, *vertices[pairs.T])
    sign = np.where(start < end, 1., -1.)
    idx = inverse.ravel()
    flux = np.bincount(face, weights=sign*q[idx])
    offset = vertices[keys[:, 0]] - mesh["face"][face]
    offset -= np.rint(offset)
    moment = np.zeros_like(mesh["face"])
    np.add.at(moment, face, sign[:, None] * (first[idx] + offset * q[idx, None]))
    p = fan["points"]
    triangles = np.stack((mesh["face"][face], p, p[fan["end"]]), axis=1)
    bary, w = POLYNOMIAL_RULE
    averages = np.concatenate([blend(np.einsum("ib,tbk->tik", bary, triangles[j:j+512])) @ w
                               for j in range(0, len(triangles), 512)])
    integral = np.bincount(face, weights=fan["area"] * averages)
    trace = np.zeros_like(moment)
    trace[:, 2] = integral / mesh["area"]
    moment += np.cross(mesh["normal"], trace * mesh["area"][:, None])
    cells, _ = transfer(mesh, flux, np.zeros_like(flux))
    change = np.zeros_like(cells)
    np.add.at(change, mesh["left"], moment)
    np.add.at(change, mesh["right"], -moment)
    cells += change / mesh["vol"][:, None]
    field, pairing = magnetic(mesh, trace)
    gap = abs(cells + BACKGROUND - field).max() / B_SCALE
    require(gap <= 1e-12, "first moment disagrees with Stokes")
    return field, flux, float(gap), pairing


def case(family, n, program, output):
    path = HERE / "observed" / f"{family}-n{n}"
    frozen = json.loads((path / "result.json").read_text())
    original, control, ref, truth = originals(family, n)
    mesh, v, groups = irregular_with_ridges(n, positions(n, "seed1"))
    pieces = list(polygon_moments(mesh, ordered_polygons(mesh, v, groups)))
    fan = chart(mesh, pieces)
    samples = field_values(mesh, tuple(MONOMIALS[family]), 2)
    packet, vertices, start = packet_for(mesh, pieces, fan, samples, original["metric_input_sha256"])
    source = path / "flux.bin"
    require(sha256(packet).hexdigest() == frozen["packet"] and sha(source) == frozen["output"]
            and ref["observations_sha256"] == frozen["reference"]
            and original["native_sha256"] == frozen["cubic"], "changed fixture or flux")
    cov = np.empty((len(mesh["area"]), 3, 3))
    for ix, _, _, _, tensor in pieces:
        cov[ix] = tensor
    rows, digest = supports(program, encode_fields(mesh, samples, BACKGROUND, cov), n**3)
    require(digest == json.loads((AUDIT / f"n{n}.json").read_text())["pins"]["support_sha256"],
            "Rust cubic support")
    coeff = np.empty((n**3, 20))
    for j, (keys, weights) in enumerate(rows):
        values = samples[keys[:, 0], 2] - samples[0, 2]
        coeff[j] = weights.T @ (values - values[0])
        coeff[j, 0] += values[0]
    blend = Blend(mesh["cell"], 2.5 * np.cbrt(mesh["vol"]), coeff)
    field, flux, gap, pairing = moments(mesh, fan, vertices, start, blend)
    imposed = mesh["area"] * (mesh["normal"] @ BACKGROUND)
    replay = float(abs(flux + imposed - np.fromfile(source, dtype="<f8")).max() / B_SCALE)
    require(replay <= 1e-12, "Rust edge mismatch")
    row = measurement(mesh, cov, field, truth["average"], "first")
    base = measurement(mesh, cov, control["field"], truth["average"], "control", control["divergence"])
    row.update(scaled_edge_gap=replay, scaled_moment_gap=gap, pairing=pairing, support=digest,
               l1_difference=row["error"] - base["error"],
               difference_allowance=float(2 * np.average(truth["uncertainty"], weights=mesh["vol"])))
    with output.open("x") as stream:
        stream.write(json.dumps(row, indent=2, allow_nan=False) + "\n")


def report(directory):
    data = {}
    trends = {}
    for family in MONOMIALS:
        for n in (8, 16):
            name = f"{family}-n{n}"
            data[name] = json.loads((directory / (name + ".json")).read_text())
        small, large = (data[f"{family}-n{n}"] for n in (8, 16))
        trends[family] = {op: large["rms"][op] < small["rms"][op] for op in DIVERGENCES}
    passed = all(all(v.values()) for v in trends.values()) and all(
        v["l1_difference"] <= v["difference_allowance"] for v in data.values())
    print(json.dumps(dict(decreasing=trends, continue_blend=passed, spatial_acceptance=False,
                          rows=data), indent=2, allow_nan=False))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--profiles", type=Path)
    cli.add_argument("--support", type=Path)
    cli.add_argument("--family", choices=MONOMIALS)
    cli.add_argument("--n", type=int, choices=(8, 16))
    args = cli.parse_args()
    controls()
    if args.profiles and args.support and args.family and args.n:
        out = args.directory.resolve(strict=True) / f"{args.family}-n{args.n}.json"
        binary = args.profiles.resolve(strict=True)
        support = args.support.resolve(strict=True)
        with TemporaryDirectory() as work:
            os.chdir(work)
            Path("curl-profiles").symlink_to(binary)
            case(args.family, args.n, support, out)
    elif not any((args.profiles, args.support, args.family, args.n)):
        report(args.directory)
    else:
        cli.error("supply all four case arguments or none to review")
