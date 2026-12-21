"""Audit one static cubic edge flux packet, or replay all four measurements."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from identity import chart
from integrals import references
from m2b_periodic_geometry import irregular_with_ridges
from m2c_localized_refinement import BACKGROUND, B_SCALE, field_values
from m2c_reduce_localized_refinement import MONOMIALS, require
from m2c_shared_face_map import sha
from m2c_shared_face_spatial import encode_fields, ordered_polygons, polygon_moments, positions
from run_case import originals


def packet_for(mesh, pieces, fan, samples, metric_digest):
    cov = np.empty((len(mesh["area"]), 3, 3))
    for ix, _, _, _, tensor in pieces:
        cov[ix] = tensor
    packet = bytearray(encode_fields(mesh, samples, BACKGROUND, cov))
    require(sha256(packet).hexdigest() == metric_digest, "original Rust input")
    _, first, start = np.unique(fan["owners"], axis=0, return_index=True, return_inverse=True)
    start = start.ravel()
    vertices = fan["points"][first] % 1.
    packet.extend(struct.pack("<8sQ", b"M2CEDG01", len(first)))
    packet.extend(vertices.astype("<f8").tobytes())
    order = np.argsort(fan["face"], kind="stable")
    for ring in np.split(order, np.cumsum(np.bincount(fan["face"]))[:-1]):
        require(np.array_equal(fan["end"][ring], np.roll(ring, -1)), "edge order")
        packet.extend(struct.pack("<Q", len(ring)))
        packet.extend(start[ring].astype("<u8").tobytes())
    return bytes(packet), vertices, start


def rate(mesh, flux):
    n = len(mesh["vol"])
    return (np.bincount(mesh["left"], weights=flux, minlength=n)
            - np.bincount(mesh["right"], weights=flux, minlength=n)) / mesh["vol"]


def arithmetic(mesh, field):
    midpoint = (field[mesh["left"]] + field[mesh["right"]]) / 2
    return mesh["area"] * np.einsum("fi,fi->f", midpoint, mesh["normal"])


def split_error(mesh, control, exact, ref, native):
    # The two signed terms add before taking an RMS. They need not be orthogonal.
    volume = mesh["vol"]
    interpolation = rate(mesh, exact - ref)
    reconstruction = rate(mesh, control - exact)
    total = interpolation + reconstruction
    gap = abs(total - native).max() / B_SCALE
    require(gap <= 1e-12, "native arithmetic replay")
    def rms(x):
        return float(np.sqrt(volume @ (x*x)))
    a, b = rms(interpolation), rms(reconstruction)
    return dict(exact_cells_rms=a, reconstruction_rms=b, total_rms=rms(total),
                cosine=float(volume @ (interpolation * reconstruction) / (a * b)),
                scaled_replay_gap=float(gap))


def score(area, flux, ref, bound):
    delta = abs(flux - ref)
    normal = delta / area / B_SCALE
    relative = delta.sum() / abs(ref).sum()
    require(np.isfinite(normal).all() and bound.sum() < abs(ref).sum(), "reference magnitude")
    # Simultaneously bound the numerator and denominator for the ranking.
    return dict(relative=float(relative),
                lower=float(max(0., delta.sum() - bound.sum()) / (abs(ref).sum() + bound.sum())),
                upper=float((delta.sum() + bound.sum()) / (abs(ref).sum() - bound.sum())),
                scaled_l1=float(delta.sum() / area.sum() / B_SCALE),
                scaled_normal_max=float(normal.max()),
                scaled_normal_uncertainty_max=float((bound / area).max() / B_SCALE))


def evaluate(binary, packet, output):
    with TemporaryDirectory() as work:
        source = Path(work) / "input"
        source.write_bytes(packet)
        subprocess.run([binary, source, output, "1"], check=True)


def run(family, n, output, binary=None):
    original, control, ref, truth = originals(family, n)
    mesh, v, groups = irregular_with_ridges(n, positions(n, "seed1"))
    pieces = list(polygon_moments(mesh, ordered_polygons(mesh, v, groups)))
    fan = chart(mesh, pieces)
    powers = tuple(MONOMIALS[family])
    samples = field_values(mesh, powers, 2)
    require(np.array_equal(mesh["vol"], control["volume"])
            and np.array_equal(mesh["cell"], truth["centroids"]), "original cells")
    packet, vertices, start = packet_for(mesh, pieces, fan, samples, original["metric_input_sha256"])
    if binary is not None:
        evaluate(binary, packet, output)
    area = mesh["area"]
    require(output.stat().st_size == 8 * len(area), "one binary64 flux per face")
    total = np.fromfile(output, dtype="<f8")
    measured = total - area * (mesh["normal"] @ BACKGROUND)
    line, bound, surface, embedded = references(mesh, fan, vertices, start, powers)
    gap = abs(surface - line)
    budget = float(area.sum() * B_SCALE)
    checks = dict(scaled_line_bound=float(bound.sum() / budget),
                  scaled_surface_gap=float(gap.sum() / budget),
                  scaled_embedded_change=float(embedded.sum() / budget),
                  scaled_normal_gap_max=float((gap / area).max() / B_SCALE))
    require(max(checks.values()) <= 1e-5, "normal flux reference")
    closure = {name: float(abs(rate(mesh, q)).max() / B_SCALE) for name, q in
               (("full", total), ("fluctuation", measured), ("line", line))}
    require(max(closure.values()) <= 1e-12, "local flux balance")
    ends = fan["end"]
    az = samples[fan["owners"], 2].mean(axis=1)
    dz = fan["points"][ends, 2] - fan["points"][:, 2]
    sampled = np.bincount(fan["face"], weights=.5 * (az + az[ends]) * dz)
    cubic = arithmetic(mesh, control["field"] - BACKGROUND)
    reference_cells = arithmetic(mesh, truth["average"])
    split = split_error(mesh, cubic, reference_cells, line, control["divergence"][:, 1])
    fields = dict(candidate=measured, sampled=sampled, zero=np.zeros_like(line),
                  arithmetic=cubic, analytic_cells=reference_cells)
    scores = {key: score(area, value, line, bound) for key, value in fields.items()}
    better = all(scores["candidate"]["upper"] < scores[key]["lower"]
                 for key in ("sampled", "zero", "arithmetic"))
    return dict(family=family, n=n, faces=len(area), edges=fan["edges"],
                metric=original["metric_input_sha256"], cubic=original["native_sha256"],
                reference=ref["observations_sha256"], packet=sha256(packet).hexdigest(),
                output=sha(output), reference_checks=checks, scaled_closure=closure,
                arithmetic_split=split, scores=scores, better=better)


def review(directory):
    verdict = {}
    for family in MONOMIALS:
        rows = []
        for n in (8, 16):
            path = directory / f"{family}-n{n}"
            row = run(family, n, path / "flux.bin")
            require(row == json.loads((path / "result.json").read_text()), "changed results")
            rows.append(row)
        decreasing = rows[1]["scores"]["candidate"]["upper"] < rows[0]["scores"]["candidate"]["lower"]
        verdict[family] = dict(decreasing=decreasing, beats_controls=all(r["better"] for r in rows))
    passes = all(all(v.values()) for v in verdict.values())
    print(json.dumps(dict(comparisons=verdict, recommend_further_tests=passes, spatial_acceptance=False),
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--binary", type=Path)
    cli.add_argument("--family", choices=MONOMIALS)
    cli.add_argument("--n", type=int, choices=(8, 16))
    args = cli.parse_args()
    if args.binary and args.family and args.n:
        out = args.directory / f"{args.family}-n{args.n}"
        out.mkdir()
        result = run(args.family, args.n, out / "flux.bin", args.binary.resolve(strict=True))
        (out / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    elif not any((args.binary, args.family, args.n)):
        review(args.directory)
    else:
        cli.error("supply all three case arguments or none to verify")
