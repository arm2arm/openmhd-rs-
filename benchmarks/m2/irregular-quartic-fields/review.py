"""Recompute the original error and divergence comparisons from all four cases."""

from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import sys
import tarfile

import numpy as np

from audit import HERE, geometry
from check_evidence import check
from m2b_o02 import face_divergence
from m2c_localized_refinement import BACKGROUND, B_SCALE
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require
from m2c_shared_face_map import sha
from run_case import originals


def measurements(archive, name, mesh, target, record):
    raw = archive.extractfile(name).read()
    tags = (b"periodic-external-field-divergence-v1", b"external", b"delivered-b-v1")
    v = target["volume"] / math.fsum(target["volume"])
    header = b"".join(struct.pack("<Q", len(tag)) + tag for tag in tags) + struct.pack("<Q", len(v))
    require(raw.startswith(header) and sha256(raw).hexdigest() == record["output"], "native identity")
    array = np.frombuffer(raw[len(header):], dtype="<f8").reshape(len(v), 6)
    require(np.isfinite(array).all(), "nonfinite data")
    b, div = array[:, :3], array[:, 3:]
    error = math.fsum(w * math.hypot(*x) for w, x in zip(v, b - BACKGROUND - target["average"]))
    scale = math.fsum(w * math.hypot(*x) for w, x in zip(v, target["average"]))
    mean = max(abs(math.fsum(v*x)) for x in (b - BACKGROUND).T) / B_SCALE
    face_gap = float(abs(face_divergence(mesh, b) - div[:, 1]).max()) / B_SCALE
    require(abs(error - record["physical_l1"]) <= 1e-12 and mean <= 1e-9 and face_gap <= 1e-12
            and abs(mean - record["scaled_mean_error"]) <= 1e-12
            and record["pairing"] <= 1e-12 and abs(face_gap - record["gap"]) <= 1e-12,
            "magnetic error, mean or arithmetic-face replay")
    for key, q in zip(DIVERGENCES, div.T):
        require(abs(math.sqrt(math.fsum(v*q*q)) - record["rms"][key]) <= 1e-12
                and abs(math.fsum(v*q)/B_SCALE - record["scaled_signed"][key]) <= 1e-12,
                "divergence replay")
    require(abs(math.fsum(v*div[:, 1])) / B_SCALE <= 1e-12, "signed arithmetic-face budget")
    return dict(record, normalized_l1=error/scale), b, div


def level(archive, mesh, family, n):
    label = f"{family}-n{n}"
    row = json.loads(archive.extractfile(label + "/result.json").read())
    audit = json.loads((HERE / f"n{n}.json").read_bytes())
    profile, control, ref, target = originals(family, n)
    require(row["n"] == n and row["family"] == family and row["weights"] == audit["row_sha256"]
            and row["reference"] == ref["observations_sha256"]
            and row["reference_uncertainty"] == ref["reference_uncertainty"] <= 1e-5
            and row["packet"] == profile["metric_input_sha256"]
            and row["cubic_native"] == profile["native_sha256"]
            and np.array_equal(mesh["vol"], target["volume"])
            and np.array_equal(mesh["cell"], target["centroids"]), "fixture, reference or weight mismatch")
    for tag in ("cubic", "quartic"):
        row[tag], b, d = measurements(archive, f"{label}/{tag}-native.bin", mesh, target, row[tag])
        if tag == "cubic":
            gap = float(max(abs(b-control["field"]).max(), abs(d-control["divergence"]).max())) / B_SCALE
            require(gap == row["scaled_control_gap"] <= 1e-12, "cubic comparison")
    u = target["uncertainty"]
    require(np.all(u >= 0) and max(u) / B_SCALE <= 1e-5, "invalid reference uncertainty")
    eta = math.fsum(target["volume"] * u) / math.fsum(target["volume"])
    difference = row["quartic"]["physical_l1"] - row["cubic"]["physical_l1"]
    decision = "unresolved" if abs(difference) <= 2*eta else "smaller" if difference < 0 else "larger"
    return dict(row, physical_l1_change=difference, uncertainty_on_change=2*eta, quartic_error=decision)


def review(path):
    check(16, check(8, None))
    meshes = {n: geometry(n, None)[0] for n in (8, 16)}
    families, binaries = {}, set()
    with tarfile.open(path) as archive:
        expected = {f"{family}-n{n}/{item}" for family in MONOMIALS for n in meshes
                    for item in ("result.json", "cubic-native.bin", "quartic-native.bin")}
        require(sorted(archive.getnames()) == sorted(expected), "archive inventory")
        for family in MONOMIALS:
            low, high = [level(archive, mesh, family, n) for n, mesh in meshes.items()]
            binaries.update((low["native_sha256"], high["native_sha256"]))
            result = dict(levels=[low, high])
            for tag in ("cubic", "quartic"):
                decrease = {k: high[tag]["rms"][k] < low[tag]["rms"][k] for k in DIVERGENCES}
                order = math.log2(low[tag]["physical_l1"] / high[tag]["physical_l1"])
                result[tag] = dict(strict_decrease=decrease, adjacent_physical_order=order)
            families[family] = result
    require(len(binaries) == 1, "all cases need the same native binary")
    passed = all(all(c["quartic"]["strict_decrease"].values()) for c in families.values())
    return dict(archive_sha256=sha(path), families=families, strict_first_refinement=passed,
                whole_cf_space=False)


if __name__ == "__main__":
    with Path(sys.argv[2]).open("x") as stream:
        json.dump(review(Path(sys.argv[1])), stream, indent=2, allow_nan=False)
        stream.write("\n")
