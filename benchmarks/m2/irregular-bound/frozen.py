"""Read the published fields and the two fixed periodic metric packets."""

import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import struct
import subprocess
import tarfile

import numpy as np
from scipy.sparse import csr_matrix

from m2b_periodic_geometry import irregular_with_ridges
from m2c_localized_refinement import BACKGROUND, B_SCALE, field_values
from m2c_reduce_localized_refinement import MONOMIALS, require
from m2c_shared_face_map import sha
from m2c_shared_face_spatial import encode_fields, ordered_polygons, polygon_moments


ROOT = Path(__file__).resolve().parents[3] / "tests/reference/m2c_shared_face_localized"
ARCHIVES = {
    "reference": ("refinement-references/observed-localized-references.tar.gz",
                  "3a33d223d0f1c2d94aff8e06441868c07efe6b88ea4c83fef290362eb233c219"),
    "cubic": ("cubic-support/original-cubic-support-study.tar.gz",
              "0ad2c13326100080d442a8a4bd2bf85b81174fd5376f201155dc7e0001ec0e77"),
    "analytic": ("all-analytic-divergence/original-three-operator-response.tar.gz",
                 "6800b9cc15b03abbb83657d467f59f10fa7bebe8432f2030c65a6ae8dc92fa11"),
}


def read_archive(key, prefix):
    path, pin = ARCHIVES[key]
    require(sha(ROOT/path) == pin, "archive digest")
    with tarfile.open(ROOT/path) as archive:
        row = json.loads(archive.extractfile(prefix + "/outputs/result.json").read())
        raw = archive.extractfile(prefix + "/outputs/observations.npz").read()
    digest = row["arrays_sha256" if key == "analytic" else "observations_sha256"]
    require(sha256(raw).hexdigest() == digest, "field digest")
    with np.load(io.BytesIO(raw), allow_pickle=False) as data:
        return row, {k: data[k] for k in data.files}


def recover_metric(family, n):
    """Recreate missing original bytes only if their published hash matches."""
    with tarfile.open(ROOT / ARCHIVES["reference"][0]) as archive:
        words = gzip.decompress(archive.extractfile(f"generators/{n}.gz").read())
    generators = np.frombuffer(words, dtype="<f8").reshape(n**3, 3)
    mesh, vertices, groups = irregular_with_ridges(n, generators)
    cov = np.empty((len(mesh["area"]), 3, 3))
    for ix, _, _, _, c in polygon_moments(mesh, ordered_polygons(mesh, vertices, groups)):
        cov[ix] = c
    potential = field_values(mesh, tuple(MONOMIALS[family]), 2)
    return encode_fields(mesh, potential, BACKGROUND, cov)


def operators(program, packet, cells, faces):
    # The Rust helper emits paired sample-minus-first entries, then four
    # entries per oriented face including the two self coefficients.
    raw = subprocess.check_output([program], input=packet)
    rows = np.frombuffer(raw, dtype=[("i", "<u8"), ("j", "<u8"), ("g", "<f8", 3)])
    require(len(rows) == 8*faces - 2*cells and np.isfinite(rows["g"]).all(), "linear map size")

    def matrix(records):
        ii = np.repeat(records["i"].astype(np.int64), 3)
        jj = 3*records["j"].astype(np.int64)[:, None] + np.arange(3)
        return csr_matrix((records["g"].ravel(), (ii, jj.ravel())), shape=(cells, 3*cells))

    return (matrix(rows[:-4*faces]), matrix(rows[-4*faces:])), sha256(raw).hexdigest()


def validate(maps, volume, centroids, cases):
    gaps = {}
    for key, (field, recorded) in cases.items():
        applied = np.column_stack([d @ field.ravel() for d in maps])
        gaps[key] = float(np.max(abs(applied - recorded[:, :2]))) / B_SCALE
    ones = np.tile([0.3, -0.2, 0.4], len(volume))
    gaps["constant"] = max(float(np.max(abs(d @ ones))) for d in maps) / B_SCALE
    # Test the linear gradient in each owner's local periodic chart.
    coo = maps[0].tocoo()
    delta = centroids[coo.col // 3] - centroids[coo.row]
    delta -= np.rint(delta)
    response = np.zeros((len(volume), 3, 3))
    np.add.at(response, (coo.row, coo.col % 3), coo.data[:, None] * delta)
    gaps["affine"] = float(np.max(abs(response - np.eye(3))))
    require(all(x <= 1e-12 for x in gaps.values()), "native response or moment mismatch")
    return gaps


def fixture(program, saved, family, n):
    label = f"{family}-n{n}"
    ref, target = read_archive("reference", label + "-reference")
    native, cubic = read_archive("cubic", "cases/" + label + "-shared-cubic-compact-metric")
    response, exact = read_archive("analytic", label + "-average")
    v = target["volume"]
    require(ref["passed"] and native["passed"] and response["sensitivity_passed"]
            and ref["case"]["exponents"] == MONOMIALS[family] and ref["case"]["mesh"] == "seed1"
            and ref["case"]["mean"] == BACKGROUND and ref["reference_uncertainty"] <= 1e-5
            and ref["observations_sha256"] == response["case"]["inputs"]["reference.npz"]
            == native["case"]["reference_output"] and np.array_equal(v, cubic["volume"])
            and np.array_equal(v, exact["volume"]) and np.all(v > 0) and abs(v.sum()-1) < 1e-12,
            "inconsistent measurements")
    nf = ref["faces"]
    if saved is not None:
        with (saved / label / "input.bin").open("rb") as stream:
            packet = stream.read(48 + 56*n**3 + 156*nf)
    else:
        packet = recover_metric(family, n)
    require(sha256(packet).hexdigest() == native["metric_input_sha256"]
            == response["case"]["metric_input_sha256"] == ref["metric_input_sha256"]
            and struct.unpack_from("<8sQQ", packet) == (b"M2CFFLD1", n**3, nf), "metric packet digest")
    data = np.frombuffer(packet, dtype="<f8", count=7*n**3, offset=48).reshape(-1, 7)
    require(np.array_equal(v, data[:, 0]) and np.array_equal(target["centroids"], data[:, 1:4]),
            "native volumes and centroids")
    maps, rows_sha = operators(program, packet, len(v), nf)
    field = target["average"] + BACKGROUND
    injected = field.copy()
    injected[:, 0] += exact["increment"]
    gaps = validate(maps, v, target["centroids"], {
        "analytic": (field, exact["analytic"]), "perturbed": (injected, exact["perturbed"]),
        "cubic": (cubic["field"], cubic["divergence"])})
    provenance = dict(metric_sha256=ref["metric_input_sha256"], rows_sha256=rows_sha, scaled_gaps=gaps)
    return maps, v/v.sum(), target, field, cubic, exact["analytic"], provenance
