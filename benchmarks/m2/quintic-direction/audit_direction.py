"""Audit one immutable prediction on the native geometry and real limiter."""
import argparse
import gzip
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import tarfile
import tempfile

import numpy as np

from archived import replay
from audit_screen import cubic_words, reconstruct
from direction import VERTICES, alignment, gram, signs
from freeze import HERE, estimate, freeze, replies
from joint import Operators, TOL
from m2c_localized_divergence_response import observe
from m2c_localized_refinement import BACKGROUND, B_SCALE
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require
from m2c_shared_face_map import sha
from review import decode, verify_metrics
from run_case import gap, geometry, metrics


SCREEN = HERE.parent / "irregular-screened"
AXIAL = HERE.parent / "irregular-components/axial"


def read(path):
    return json.loads(path.read_bytes())


def members(path, pin, *names):
    require(sha(path) == pin, "archive identity")
    with tarfile.open(path) as archive:
        return [archive.extractfile(name).read() for name in names]


def correction(ops, base, path, archive_pin, prefix, row, axial=False):
    names = ("traces.bin", "witness-native.bin") if axial else ("trace.bin", "screen-native.bin")
    trace, data = members(path, archive_pin, *(prefix+name for name in names))
    require(sha256(trace).hexdigest() == row["trace_sha256"], "paired correction trace")
    delta = np.frombuffer(trace, dtype="<f8")
    if axial:
        delta = delta.reshape(-1, 3)
        require(not delta[:, :2].any(), "non-axial reference control")
        delta = delta[:, 2]
    restored, budget = reconstruct(ops, base, delta)
    receipt = row["delivered" if axial else "observation"]
    field, response = decode(data, receipt["output"], row["n"])
    require(field.tobytes() == restored.astype("<f8").tobytes(), "paired trace replay")
    return field, response, budget


def audit(family, n, seal, program=None, save=None):
    require(seal == freeze(family, n), "sealed prediction")
    base, dc, high, dq, trace, _ = replies(family, n)
    proxy = np.frombuffer(estimate(base, high), dtype="<f8").reshape(-1, 3)
    case, mesh, cov, cubic, ctrl, ref, target = geometry(family, n)
    ops = Operators(mesh)
    v = ops.v / math.fsum(ops.v)
    screen = read(SCREEN/"audit.json")
    level = next(row for row in screen["families"][family]["levels"] if row["n"] == n)
    earlier = read(SCREEN/"verification.json")
    withheld = next(row for row in earlier["cases"] if (row["family"], row["n"]) == (family, n))
    quintic = read(HERE.parent/"quintic-stokes/review.json")
    source = next(row for row in quintic["measurements"][family] if row["n"] == n)
    require(source["metric"] == ctrl["metric_input_sha256"] == level["metric_input_sha256"]
            == withheld["metric_input_sha256"] and source["cubic"]["archived_reference"] == ref["observations_sha256"]
            and source["cubic"]["output"] == level["cubic_output_sha256"] == seal["cubic"]
            and source["quintic"]["output"] == seal["quintic"] and quintic["archive_sha256"] == seal["archive"]
            and level["binary_sha256"] == withheld["binary_sha256"]
            and np.array_equal(base, cubic["field"]) and np.array_equal(dc, cubic["divergence"]),
            "identical sampled inputs, observer and controls")
    require(trace.shape == (len(ops.l), 3) and not trace[:, :2].any(), "axial quintic trace")
    restored, pairing = reconstruct(ops, np.broadcast_to(BACKGROUND, base.shape), trace[:, 2])
    stokes_gap = gap(high, restored)
    prefix = f"{family}-n{n}/"
    screened, ds, screen_budget = correction(ops, base, SCREEN/"observations.tar.gz",
                                             screen["archive_sha256"], prefix, level)
    prior, = members(SCREEN/"predictions.tar.gz", earlier["archive_sha256"], prefix+"prediction.bin")
    withheld_field, _ = cubic_words(prior, withheld["output_sha256"], n)
    actual = base-BACKGROUND-target["average"]
    regions = alignment(mesh["cell"], v, actual, proxy, -withheld_field)
    require(abs(regions["all"]["withheld"]-withheld["total"]["cosine"]) <= TOL,
            "original prediction sign and alignment")
    allowance = 2*math.fsum(v*target["uncertainty"])
    require(abs(allowance-source["difference_allowance"]) <= TOL and ref["reference_uncertainty"] <= 1e-5,
            "uncertainty on physical L1")

    if program is not None:
        require(sha(program) == level["binary_sha256"], "pinned observer")
        Path("curl-profiles").symlink_to(program)
    interior_file = f"{family}-n{n}.bin.gz"

    def evaluate(label, field, expected=None):
        require(field[:, 2].tobytes() == base[:, 2].tobytes() and np.all(base[:, 2] == BACKGROUND[2]),
                "constant vertical field")
        if program is None:
            response, receipt = replay(mesh, cov, n, field, expected, HERE/interior_file)
        else:
            response, _, receipt = observe(mesh, cov, case, field, label)
            if label == "interior" and save is not None:
                raw = Path("interior-native.bin").read_bytes()
                with (save/interior_file).open("xb") as out:
                    out.write(gzip.compress(raw, mtime=0))
        row = metrics(field, response, ops.v, target["average"])
        verify_metrics(v, field, response, target["average"], row)
        row["observation"] = receipt
        row["fresh_gap"] = gap(ops.apply(field, ops.limiter(field)), response)
        if expected is not None:
            row["archive_gap"] = gap(response, expected)
        row["within_cubic_l1"] = row["physical_l1"] <= source["cubic"]["physical_l1"]+allowance
        return row, response

    fixed, responses = {}, {}
    for key, field, expected in zip(VERTICES, (base, high, screened), (dc, dq, ds)):
        fixed[key], responses[key] = evaluate(key, field, expected)
        prior_metrics = level["corrected"] if key == "screened" else source[key]
        require(abs(fixed[key]["physical_l1"]-prior_metrics["physical_l1"]) <= TOL, "archived physical L1")
    require(fixed["screened"]["observation"] == level["observation"], "screened binary replay")
    interior = base + ((high-base)+(screened-base))/3.
    fixed["interior"], mixed = evaluate("interior", interior)
    interpolation = sum(responses.values())/3.
    gap(mixed[:, :2], interpolation[:, :2])
    deviation = math.sqrt(math.fsum(v*(mixed[:, 2]-interpolation[:, 2])**2))
    matrices = {op: gram(ops.v, responses, op) for op in DIVERGENCES[:2]}

    old = read(SCREEN/"attribution.json")["families"][family][f"n{n}"]

    def prediction(name, field):
        scores = signs(v, actual, proxy, field-base, target["uncertainty"])
        original = old[name]["total"]
        require(abs(scores["slope"]["observed"]-original["right_slope"]) <= TOL
                and abs(scores["finite"]["observed"]-original["physical_l1_change"]) <= TOL,
                "original physical derivative and finite change")
        return scores

    result = dict(seal=seal, observer=level["binary_sha256"], metric=source["metric"],
                  reference=ref["observations_sha256"], difference_allowance=allowance,
                  region_cosines=regions, fixed=fixed, signed_grams=matrices,
                  limited_interpolation_gap_rms=deviation, quintic_replay_gap=stokes_gap,
                  quintic_pairing=pairing, screened_pairing=screen_budget,
                  screened_prediction=prediction("screened", screened))
    # These directions depend on the target. No reference-dependent state
    # reaches the interpolation, signed Gram matrices or prediction input.
    if n == 16:
        witness = read(AXIAL/"audit.json")["families"][family]
        require(witness["binary_sha256"] == level["binary_sha256"] and witness["all_three_and_l1"]
                and witness["metrics_sha256"] == source["metric"], "reference control")
        b, d, budget = correction(ops, base, AXIAL/(family+".tar.gz"), witness["archive_sha256"],
                                  "", witness, axial=True)
        measured, _ = evaluate("axial", b, d)
        require(measured["observation"] == witness["delivered"], "axial binary replay")
        result["axial_with_reference"] = dict(observed=measured, pairing=budget,
                                              prediction=prediction("axial_with_reference", b))
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("family", choices=MONOMIALS)
    cli.add_argument("n", type=int, choices=(8, 16))
    cli.add_argument("seal", type=Path)
    cli.add_argument("program", type=Path, nargs="?", help="omit for archived replay")
    cli.add_argument("--save", type=Path, help="empty output directory for the new native interior record")
    args = cli.parse_args()
    if args.save and not args.program:
        cli.error("--save requires a native observer")
    binary = args.program.resolve(strict=True) if args.program else None
    save = args.save.resolve(strict=True) if args.save else None
    sealed = read(args.seal)
    old = Path.cwd()
    with tempfile.TemporaryDirectory() as work:
        try:
            os.chdir(work)
            result = audit(args.family, args.n, sealed, binary, save)
        finally:
            os.chdir(old)
    print(json.dumps(result, indent=2, allow_nan=False, sort_keys=True))
