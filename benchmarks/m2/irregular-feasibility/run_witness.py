"""One 16³ feasibility calculation and an independent physical diagnostic."""

import argparse
import json
import math
import os
from pathlib import Path

import numpy as np
import scipy

from feasibility import Problem
from joint import Operators, TOL
from m2c_localized_divergence_response import observe
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require
from m2c_shared_face_map import sha
from review import verify_metrics
from run_case import BACKGROUND, B_SCALE, fixtures, gap, geometry, metrics


def limits(family):
    _, record, cubic, _, ref = fixtures(family, 8)
    require(np.array_equal(cubic["volume"], ref["volume"]), "coarse volumes")
    original = metrics(cubic["field"], cubic["divergence"], cubic["volume"], ref["average"])
    caps = {k: record["divergence"][k]["rms"] for k in DIVERGENCES}
    require(all(abs(value-original["rms"][k]) <= TOL for k, value in caps.items()), "original caps")
    return caps


def compare(witness, baseline, caps, uncertainty):
    change = witness["physical_l1"] - baseline["physical_l1"]
    signed = {k: witness["rms"][k] - cap for k, cap in caps.items()}
    cost = change + 2*uncertainty
    return dict(physical_change=change, uncertainty_on_change=2*uncertainty,
                conservative_change=cost, signed_cap_gaps=signed,
                witnessed=cost <= 0. and all(signed[k] < 0 for k in DIVERGENCES[:2]),
                limited_below_cap=signed["face_limited"] < 0)


def delivered(ops, problem, trace):
    increment = ops.curl(trace)
    pairing = float(max(abs(np.sum(ops.v[:, None]*increment, axis=0)))) / B_SCALE
    require(pairing <= TOL, "paired Stokes increment")
    curl_gap = gap(increment.ravel(), problem.c @ trace.ravel())
    norm = np.linalg.norm(trace, axis=1)
    return problem.initial + increment, dict(scaled_budget=pairing, sparse_curl_gap=curl_gap,
                                            maximum=float(max(norm)),
                                            rms=float(np.sqrt(np.average(norm**2, weights=ops.mass))))


def setup(family):
    caps = limits(family)
    case, mesh, covariance, cubic, control, ref, target = geometry(family, 16)
    ops = Operators(mesh)
    require(len(ops.mass) == 32229 and len(ops.v) == 4096 and abs(math.fsum(ops.v)-1) <= TOL
            and min(ops.v) > 0., "fine geometry and volume partition")
    problem = Problem(ops, cubic["field"], target["average"] + BACKGROUND,
                      [caps[k] for k in DIVERGENCES[:2]])
    return caps, case, mesh, covariance, cubic, control, ref, target, ops, problem


def run(program, family):
    caps, case, mesh, cov, cubic, control, ref, target, ops, problem = setup(family)
    Path("curl-profiles").symlink_to(program)
    v = ops.v / math.fsum(ops.v)
    checks = dict(maps=problem.audit(ops), volume_adjoints=ops.check_adjoint(ops.limiter(problem.initial)))
    original, _, before = observe(mesh, cov, case, problem.initial, "original")
    checks["original"] = gap(original, cubic["divergence"])
    checks["original_model"] = gap(ops.apply(problem.initial, ops.limiter(problem.initial)), original)
    baseline = metrics(problem.initial, original, ops.v, target["average"])
    verify_metrics(v, problem.initial, original, target["average"], baseline)

    trace, stats = problem.search()
    trace.astype("<f8").tofile("traces.bin")
    field, totals = delivered(ops, problem, trace)
    measured, _, after = observe(mesh, cov, case, field, "witness")
    checks["native_linear"] = gap((problem.d @ field.ravel()).reshape(2, -1).T, measured[:, :2])
    checks["fresh"] = gap(ops.apply(field, ops.limiter(field)), measured)
    witness = metrics(field, measured, ops.v, target["average"])
    verify_metrics(v, field, measured, target["average"], witness)
    uncertainty = math.fsum(v * target["uncertainty"])
    decision = compare(witness, baseline, caps, uncertainty)
    return dict(family=family, n=16, faces=len(trace), caps=caps, metrics_sha256=control["metric_input_sha256"],
                reference_sha256=ref["observations_sha256"], cubic_sha256=control["observations_sha256"],
                scaled_reference_uncertainty=ref["reference_uncertainty"], binary_sha256=sha(program),
                original=before, delivered=after, baseline=baseline, witness=witness, decision=decision,
                trace_sha256=sha("traces.bin"), trace=totals, optimization=stats, checks=checks,
                numpy=np.__version__, scipy=scipy.__version__)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    parser.add_argument("family", choices=MONOMIALS)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    binary = args.program.resolve(strict=True)
    args.output.mkdir()
    os.chdir(args.output)
    result = run(binary, args.family)
    Path("result.json").write_text(json.dumps(result, indent=2, allow_nan=False, sort_keys=True) + "\n")
    print(result["decision"])
