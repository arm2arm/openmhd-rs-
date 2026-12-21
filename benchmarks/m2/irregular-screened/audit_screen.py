"""Audit four native records, reading the reference only after the trial."""

import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import struct
import tarfile
import tempfile

import numpy as np

from joint import Operators, TOL
from m2b_o02 import face_divergence
from m2c_localized_refinement import BACKGROUND, B_SCALE, CUBIC_LABELS
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require
from m2c_shared_face_map import sha
from m2c_shared_face_spatial import encode_fields
from review import decode, verify_metrics
from run_case import gap, geometry, metrics
from screen import OPTIONS


def cubic_words(raw, digest, n):
    label, sampling = CUBIC_LABELS["shared"]
    tags = (label.encode(), b"cubic-compact-metric", sampling.encode())
    header = b"".join(struct.pack("<Q", len(tag)) + tag for tag in tags) + struct.pack("<Q", n**3)
    require(sha256(raw).hexdigest() == digest and raw.startswith(header), "original cubic record")
    data = np.frombuffer(raw[len(header):], dtype="<f8").reshape(n**3, 6)
    require(np.isfinite(data).all(), "finite native cubic data")
    return data[:, :3], data[:, 3:]


def reconstruct(ops, base, trace):
    require(trace.shape == ops.mass.shape and np.isfinite(trace).all(), "trace length or data")
    # Expand n cross (0,0,f) by components, independent of the sparse map.
    paired = np.zeros_like(base)
    for k, sign in ((0, 1.), (1, -1.)):
        flux = sign*ops.area_vector[:, 1-k]*trace
        np.add.at(paired[:, k], ops.l, flux)
        np.add.at(paired[:, k], ops.r, -flux)
    budget = max(abs(math.fsum(x)) for x in paired.T)/B_SCALE
    require(budget <= TOL, "paired exchange")
    return base + paired/ops.v[:, None], budget


def audit_case(archive, family, n):
    def read(name):
        return archive.extractfile(f"{family}-n{n}/" + name).read()

    row = json.loads(read("result.json"))
    case, mesh, covariance, original, control, ref, target = geometry(family, n)
    ops = Operators(mesh)
    v = ops.v/math.fsum(ops.v)
    require(row["family"] == family and row["n"] == n and row["options"] == OPTIONS
            and row["generator_sha256"] == case["generator_sha256"] and row["faces"] == len(ops.l)
            and all(row[k] == control[k] for k in ("metric_input_sha256", "third_moment_input_sha256")),
            "original geometry, potential and settings")
    base, q0 = cubic_words(read("native.bin"), row["cubic_output_sha256"], n)
    obs = row["observation"]
    b, q = decode(read("screen-native.bin"), obs["output"], n)
    raw = read("trace.bin")
    require(sha256(raw).hexdigest() == row["trace_sha256"], "trace digest")
    expected, budget = reconstruct(ops, base, np.frombuffer(raw, dtype="<f8"))
    require(np.array_equal(expected, b) and np.all(base[:, 2] == BACKGROUND[2])
            and b[:, 2].tobytes() == base[:, 2].tobytes(), "replayed field and axial component")
    require(sha256(encode_fields(mesh, b, BACKGROUND, covariance)).hexdigest() == obs["input"],
            "delivered field packet")
    row["paired_scaled_budget"] = budget
    row["cubic_replay_gap"] = max(gap(base, original["field"]), gap(q0, original["divergence"]))
    row["reference_uncertainty"] = ref["reference_uncertainty"]
    row["uncertainty_on_change"] = 2*math.fsum(v*target["uncertainty"])
    scale = math.fsum(v*np.sum((base-BACKGROUND)**2, axis=1))
    ell2 = (math.fsum(ops.v)**(1/3)/(2*math.pi))**2
    for key, tag, field, response in (("baseline", "initial", base, q0), ("corrected", "final", b, q)):
        result = metrics(field, response, ops.v, target["average"])
        verify_metrics(v, field, response, target["average"], result)
        result["operator_gap"] = gap(ops.apply(field, ops.limiter(field)), response)
        result["arithmetic_gap"] = gap(face_divergence(mesh, field), response[:, 1])
        change = math.fsum(v*np.sum((field-base)**2, axis=1))
        penalty = ell2*math.fsum(v*np.sum(response**2, axis=1))
        energy = (change + penalty)/(2*scale)
        require(abs(energy-row["stats"][tag]) <= TOL*max(1., energy), "native energy replay")
        result["change_rms_relative"] = math.sqrt(change/scale)
        result["divergence_penalty"] = penalty/(2*scale)
        row[key] = result

    require(0 <= row["stats"]["final"] <= row["stats"]["initial"]
            and 0 <= row["stats"]["iterations"] <= OPTIONS["maxiter"], "search bounds")
    change = row["corrected"]["physical_l1"]-row["baseline"]["physical_l1"]
    row["physical_l1_change"] = change
    row["preserved_l1"] = change <= row["uncertainty_on_change"]
    return row


def compare(first, last):
    delta = {op: last["rms"][op]-first["rms"][op] for op in DIVERGENCES}
    return dict(raw_rms_change=delta, decreases=sum(x < 0 for x in delta.values()),
                adjacent_physical_order=math.log2(first["physical_l1"]/last["physical_l1"]))


def report(path):
    old = Path.cwd()
    families, binaries = {}, set()
    with tempfile.TemporaryDirectory() as work, tarfile.open(path) as archive:
        expected = {f"{family}-n{n}/{item}" for family in MONOMIALS for n in (8, 16)
                    for item in ("result.json", "native.bin", "screen-native.bin", "trace.bin")}
        require(sorted(archive.getnames()) == sorted(expected)
                and all(a.isfile() for a in archive.getmembers()), "four complete records")
        try:
            os.chdir(work)
            for family in MONOMIALS:
                levels = [audit_case(archive, family, n) for n in (8, 16)]
                binaries.update(r["binary_sha256"] for r in levels)
                comparisons = {key: compare(levels[0][key], levels[1][key]) for key in ("baseline", "corrected")}
                families[family] = dict(levels=levels, comparisons=comparisons)
        finally:
            os.chdir(old)
    require(len(binaries) == 1, "same Rust executable")
    decreases = sum(f["comparisons"]["corrected"]["decreases"] for f in families.values())
    kept = sum(r["preserved_l1"] for f in families.values() for r in f["levels"])
    return dict(archive_sha256=sha(path), families=families, strict_decreases=decreases, preserved_l1=kept,
                first_screen_pass=decreases == 6 and kept == 4, whole_cf_space=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    print(json.dumps(report(args.archive), indent=2, sort_keys=True, allow_nan=False))
