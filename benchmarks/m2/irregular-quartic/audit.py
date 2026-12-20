"""Audit one original localized geometry. No field or solver is advanced."""

import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import tarfile

import numpy as np
import scipy

from m2b_periodic_geometry import irregular_with_ridges
from m2c_localized_refinement import BACKGROUND, field_values, third_polygon_moments
from m2c_reduce_localized_refinement import require
from m2c_shared_face_map import sha
from m2c_shared_face_spatial import encode_fields, ordered_polygons, polygon_moments
from moments import correct, lifted_row, polygon_targets, reverse_check


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2] / "tests/reference/m2c_shared_face_localized"
REFERENCE = ROOT / "refinement-references/observed-localized-references.tar.gz"
CUBIC = ROOT / "cubic-support/original-cubic-support-study.tar.gz"
SCHEMA = "openmhd.irregular-quartic-audit.v1"
LIMITS = dict(cubic_moment_error=1e-10, quartic_moment_error=1e-10, preservation=1e-12,
              quadrature=1e-12, constant=1e-12, reversed_row=1e-12,
              paired_exchange=1e-12, application_roundoff=1e-12)


def geometry(n, saved):
    require(sha(REFERENCE) == "3a33d223d0f1c2d94aff8e06441868c07efe6b88ea4c83fef290362eb233c219"
            and sha(CUBIC) == "0ad2c13326100080d442a8a4bd2bf85b81174fd5376f201155dc7e0001ec0e77",
            "changed original archive")
    with tarfile.open(REFERENCE) as ref, tarfile.open(CUBIC) as profiles:
        words = gzip.decompress(ref.extractfile(f"generators/{n}.gz").read())
        path = f"cases/xy-n{n}-shared-cubic-compact-metric/outputs/result.json"
        original = json.loads(profiles.extractfile(path).read())
    require(sha256(words).hexdigest() == original["case"]["generator_sha256"], "generator digest")
    mesh, vertices, groups = irregular_with_ridges(n, np.frombuffer(words, "<f8").reshape(n**3, 3))
    count = len(mesh["area"])
    h = np.cbrt(mesh["vol"])
    h = (h[mesh["left"]] + h[mesh["right"]]) / 2
    cov, third = np.empty((count, 3, 3)), np.empty((count, 10), dtype="<f8")
    fourth, reference = np.empty((count, 15)), np.empty((count, 35))
    for ix, d, e, area, covariance in polygon_moments(mesh, ordered_polygons(mesh, vertices, groups)):
        cov[ix] = covariance
        third[ix] = third_polygon_moments(d, e, area, mesh["normal"][ix])
        scale = h[ix, None, None]
        fourth[ix], reference[ix] = polygon_targets(d / scale, e / scale, area)
    # The original A samples enter only the archived input identity.
    packet = encode_fields(mesh, field_values(mesh, (1, 1, 0), 2), BACKGROUND, cov)
    extension = b"M2CCUB01" + third.tobytes()
    pins = dict(metric_sha256=sha256(packet).hexdigest(), third_sha256=sha256(extension).hexdigest())
    require(pins["metric_sha256"] == original["metric_input_sha256"]
            and pins["third_sha256"] == original["third_moment_input_sha256"], "original metric words")
    if saved is not None:
        require(saved.read_bytes() == packet + extension, "saved input differs")
    return mesh, h, cov, third, fourth, reference, packet, pins


def supports(program, packet, count):
    raw = subprocess.check_output([program.resolve(strict=True)], input=packet)
    dtype = np.dtype([("key", "<i8", 4), ("coefficients", "<f8", 20)])
    rows, offset = [], 0
    for _ in range(count):
        size, = struct.unpack_from("<Q", raw, offset)
        offset += 8
        data = np.frombuffer(raw, dtype, size, offset)
        offset += size * dtype.itemsize
        require(np.all(data["key"][:, 0] < count) and np.all(data["key"][:, 0] >= 0)
                and np.isfinite(data["coefficients"]).all(), "invalid native support")
        rows.append((data["key"], data["coefficients"]))
    require(offset == len(raw), "trailing support data")
    return rows, sha256(raw).hexdigest()


def face_audit(mesh, rows, i, h, cov, third, fourth, reference):
    face, shift = mesh["face"][i], mesh["image"][i]
    l, r = mesh["left"][i], mesh["right"][i]
    keys, x, a = lifted_row(rows, mesh["cell"], face, l, r, shift, cov, third, h)
    w, ratio, condition = correct(x, a, fourth)
    reversed_keys, y, b = lifted_row(rows, mesh["cell"], face-shift, r, l, -shift, cov, third, h)
    reversed_keys[:, 1:] += shift
    require(np.array_equal(keys, reversed_keys), "periodic image reversal")
    reverse, singular_ratio = reverse_check(y, b, reference[20:])
    gain = float(abs(w).sum())
    base = float(abs(a).sum())
    # A row times the oriented area vector specifies all its Stokes exchanges.
    s = mesh["generators"]
    backwards = s[l] - shift - s[r]
    backwards /= np.linalg.norm(backwards)
    paired = np.outer(w, mesh["normal"][i]) + np.outer(reverse, backwards)
    mu = len(w) * 2.**-53
    measured = dict(samples=len(w), pivot_ratio=ratio, condition=condition, singular_ratio=singular_ratio,
                    cubic_gain=base, corrected_gain=gain, gain_ratio=gain/base, correction=np.linalg.norm(w-a),
                    cubic_moment_error=max(abs(a @ x[:, :20] - reference[:20])),
                    original_quartic_defect=max(abs(a @ x[:, 20:] - reference[20:])),
                    quartic_moment_error=max(abs(w @ x - reference)),
                    preservation=max(abs((w-a) @ x[:, :20])),
                    quadrature=max(abs(fourth-reference[20:])), constant=abs(w.sum()-1),
                    reversed_row=abs(w-reverse).sum()/max(1., gain),
                    paired_exchange=np.linalg.norm(paired, axis=1).sum()/max(1., gain),
                    application_roundoff=mu/(1-mu)*gain)
    return measured, keys, w


def audit(n, program, saved):
    mesh, h, cov, third, fourth, truth, packet, pins = geometry(n, saved)
    rows, pins["support_sha256"] = supports(program, packet, n**3)
    measurements, digest = {}, sha256()
    for i in range(len(h)):
        try:
            values, keys, w = face_audit(mesh, rows, i, h[i], cov[i], third[i], fourth[i], truth[i])
        except ValueError as exc:
            raise ValueError(f"rejected face {i} ({exc})") from exc
        for key, value in values.items():
            measurements.setdefault(key, []).append(value)
        digest.update(struct.pack("<Q", len(w)))
        digest.update(keys.astype("<i8").tobytes())
        digest.update(w.astype("<f8").tobytes())
    stats = {}
    for key, values in measurements.items():
        require(np.isfinite(values).all(), "nonfinite face metric")
        stats[key] = dict(minimum=float(min(values)), maximum=float(max(values)),
                          median=float(np.median(values)), minimum_face=int(np.argmin(values)),
                          maximum_face=int(np.argmax(values)))
    checks = {k: stats[k]["maximum"] <= limit for k, limit in LIMITS.items()}
    checks.update(rank=stats["samples"]["minimum"] > 35 and stats["pivot_ratio"]["minimum"] >= 1e-10
                  and stats["singular_ratio"]["minimum"] >= 1e-10,
                  condition=stats["condition"]["maximum"] <= 1e8)
    return dict(n=n, cells=n**3, faces=len(h), periodic_faces=int(np.any(mesh["image"], axis=1).sum()),
                numpy=np.__version__, scipy=scipy.__version__, pins=pins, row_sha256=digest.hexdigest(),
                stats=stats, checks=checks, passed=all(checks.values()))


def main(args):
    sources = {p: sha(HERE / p) for p in ("PROTOCOL.md", "moments.py", "support.rs", "audit.py")}
    prerequisite = None
    if args.n == 16:
        require(args.coarse is not None, "8³ result required first")
        coarse = json.loads(args.coarse.read_bytes())
        require(coarse["schema"] == SCHEMA and coarse["n"] == 8 and coarse["sources"] == sources
                and coarse["passed"] is True and all(coarse["checks"].values()), "failed coarse gate")
        prerequisite = sha(args.coarse)
    result = audit(args.n, args.program, args.saved)
    result.update(schema=SCHEMA, sources=sources, coarse_sha256=prerequisite, whole_cf_space=False)
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    require(result["passed"], "face audit failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    parser.add_argument("n", type=int, choices=(8, 16))
    parser.add_argument("output", type=Path)
    parser.add_argument("--saved", type=Path)
    parser.add_argument("--coarse", type=Path)
    main(parser.parse_args())
