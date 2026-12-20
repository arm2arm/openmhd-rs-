"""A single three-cap witness construction from zero, followed by native checks."""

import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path

import numpy as np
import scipy

from joint import TOL
from m2c_localized_divergence_response import observe
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require
from m2c_shared_face_map import sha
from nonlinear import Limited, Nonlinear
from review import verify_metrics
from run_case import BACKGROUND, gap, metrics
from run_witness import compare, delivered, setup


def component(v, b):
    """Absolute code-unit Bz deviation and digest of the delivered z words."""
    z = b[:, 2]
    dz = z - BACKGROUND[2]
    return dict(rms=math.sqrt(math.fsum(v * dz * dz) / math.fsum(v)),
                maximum=float(max(abs(dz))), z_sha256=sha256(z.astype("<f8").tobytes()).hexdigest())


def check_field(ops, problem, b, q):
    active = Limited(ops, b)
    return dict(linear=gap((problem.d @ b.ravel()).reshape(2, -1).T, q[:, :2]),
                limiter=gap(active.alpha, ops.limiter(b)),
                limited=gap(active.value, q[:, 2]),
                active_ratios=int(np.sum((active.alpha > 0) & (active.alpha < 1))))


def run(program, family, *, model=Nonlinear):
    caps, case, mesh, cov, cubic, control, ref, target, ops, _ = setup(family)
    problem = model(ops, cubic["field"], target["average"] + BACKGROUND, [caps[k] for k in DIVERGENCES])
    v = ops.v / math.fsum(ops.v)
    Path("curl-profiles").symlink_to(program)
    checks = dict(maps=problem.audit(ops), volume_adjoints=ops.check_adjoint(ops.limiter(problem.initial)))
    original, _, before = observe(mesh, cov, case, problem.initial, "original")
    checks["original"] = gap(original, cubic["divergence"])
    checks["baseline"] = check_field(ops, problem, problem.initial, original)
    baseline = metrics(problem.initial, original, ops.v, target["average"])
    verify_metrics(v, problem.initial, original, target["average"], baseline)
    require(max(abs(target["average"][:, 2])) <= TOL, "analytic fluctuation lies in xy")

    trace, stats = problem.search()
    trace.astype("<f8").tofile("traces.bin")
    field, totals = delivered(ops, problem, trace)
    measured, _, after = observe(mesh, cov, case, field, "witness")
    checks["delivered"] = check_field(ops, problem, field, measured)
    witness = metrics(field, measured, ops.v, target["average"])
    verify_metrics(v, field, measured, target["average"], witness)
    decision = compare(witness, baseline, caps, math.fsum(v * target["uncertainty"]))
    return dict(family=family, n=16, faces=len(trace), caps=caps, metrics_sha256=control["metric_input_sha256"],
                reference_sha256=ref["observations_sha256"], cubic_sha256=control["observations_sha256"],
                scaled_reference_uncertainty=ref["reference_uncertainty"], binary_sha256=sha(program),
                original=before, delivered=after, baseline=baseline, witness=witness, decision=decision,
                all_three_and_l1=decision["witnessed"] and decision["limited_below_cap"],
                z_component=dict(baseline=component(ops.v, problem.initial), witness=component(ops.v, field)),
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
    print(result["decision"], result["all_three_and_l1"], result["z_component"])
