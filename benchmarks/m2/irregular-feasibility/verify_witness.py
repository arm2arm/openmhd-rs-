"""Verify the stored traces, the native field words and every cap without a search."""

import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import tarfile
import tempfile

import numpy as np

from m2b_o02 import face_divergence
from m2c_localized_divergence_response import observe
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require
from m2c_shared_face_map import sha
from m2c_shared_face_spatial import encode_fields
from review import decode, verify_metrics
from run_case import BACKGROUND, gap, metrics
from run_witness import compare, delivered, setup


def load_trace(raw, digest, faces):
    require(sha256(raw).hexdigest() == digest and len(raw) == 24*faces, "trace bytes")
    trace = np.frombuffer(raw, dtype="<f8").reshape(faces, 3)
    require(np.isfinite(trace).all(), "finite traces")
    return trace


def verify_case(path, family, program):
    with tarfile.open(path) as archive:
        require(sorted(archive.getnames()) == ["result.json", "traces.bin", "witness-native.bin"],
                "complete witness archive")
        record = json.loads(archive.extractfile("result.json").read())
        trace = load_trace(archive.extractfile("traces.bin").read(), record["trace_sha256"], record["faces"])
        raw = archive.extractfile("witness-native.bin").read()
    caps, case, mesh, cov, cubic, control, ref, target, ops, problem = setup(family)
    require(record["family"] == family and record["n"] == 16 and record["faces"] == len(ops.mass)
            and record["caps"] == caps and record["metrics_sha256"] == control["metric_input_sha256"]
            and record["cubic_sha256"] == control["observations_sha256"]
            and record["reference_sha256"] == ref["observations_sha256"]
            and record["scaled_reference_uncertainty"] == ref["reference_uncertainty"],
            "registered coarse and fine evidence")
    problem.audit(ops)
    ops.check_adjoint(ops.limiter(problem.initial))
    receipt = record["delivered"]
    field, q = decode(raw, receipt["output"], 16)
    replayed, totals = delivered(ops, problem, trace)
    require(replayed.astype("<f8").tobytes() == field.tobytes() and totals == record["trace"]
            and sha256(encode_fields(mesh, field, BACKGROUND, cov)).hexdigest() == receipt["input"],
            "paired field and native input bytes")
    if program is not None:
        Path("curl-profiles").symlink_to(program)
        _, _, replay = observe(mesh, cov, case, replayed, "verify")
        require(replay == receipt, "native observer output bytes")
    v = ops.v / math.fsum(ops.v)
    for name, b, d in (("baseline", cubic["field"], cubic["divergence"]), ("witness", field, q)):
        gap((problem.d @ b.ravel()).reshape(2, -1).T, d[:, :2])
        gap(ops.apply(b, ops.limiter(b)), d)
        gap(face_divergence(mesh, b), d[:, 1])
        verify_metrics(v, b, d, target["average"], record[name])
        require(metrics(b, d, ops.v, target["average"]) == record[name], "recorded metrics")
    uncertainty = math.fsum(v * target["uncertainty"])
    decision = compare(record["witness"], record["baseline"], caps, uncertainty)
    # Independent decisions from unrounded volume sums, including the
    # conservative allowance for evaluating both fields against the reference.
    rms = {name: math.sqrt(math.fsum(v*x*x)) for name, x in zip(DIVERGENCES, q.T)}
    values = [math.fsum(w * math.hypot(*err) for w, err in zip(v, b - BACKGROUND - target["average"]))
              for b in (field, cubic["field"])]
    require(decision == record["decision"]
            and decision["witnessed"] == (values[0]+2*uncertainty <= values[1]
                                          and all(rms[k] < caps[k] for k in DIVERGENCES[:2]))
            and decision["limited_below_cap"] == (rms["face_limited"] < caps["face_limited"]),
            "independent decision")
    return dict(archive_sha256=sha(path), **record)


def verify(directory, program=None):
    old = Path.cwd()
    results = {}
    for family in MONOMIALS:
        path = (Path(directory) / (family + ".tar.gz")).resolve()
        with tempfile.TemporaryDirectory() as work:
            try:
                os.chdir(work)
                results[family] = verify_case(path, family, program)
            finally:
                os.chdir(old)
    return dict(families=results, both_witnessed=all(r["decision"]["witnessed"] for r in results.values()),
                both_limited_below_cap=all(r["decision"]["limited_below_cap"] for r in results.values()),
                whole_cf_space=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--program", type=Path, help="optionally rerun the Rust observer on the two fields")
    args = parser.parse_args()
    binary = args.program.resolve(strict=True) if args.program else None
    print(json.dumps(verify(args.directory, binary), sort_keys=True, indent=2, allow_nan=False))
