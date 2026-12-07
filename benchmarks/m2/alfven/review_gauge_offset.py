"""Audit the constant guide-field gauge and mean on an accepted C02 trace."""

import argparse
from fractions import Fraction
import gzip
import json
import math
from pathlib import Path

from evolution_inputs import FACE_RECONSTRUCTIONS, evolution_profile, require
from oblique_wave import AMPLITUDE, END, GUIDE
from review_evolution import RawLines, header, read, read_stage
from review_initial import MEAN_LIMIT, number
from stitch_residual_segments import copy_snapshot


def audit(file, native):
    case = native["case"]
    require(native["returncode"] == 0 and native["timed_out"] is False, "complete original native wave")
    parallel = {"travelling": 0, "standing": 1}[case["wave"]]
    stream = RawLines(file)
    first = stream.line()
    header(first, case, parallel)
    fields = list(map(number, first.split()[4:]))
    guide, velocity = fields[3:6], fields[6:9]
    rate = []
    exact_rate = []
    for j, k in ((1, 2), (2, 0), (0, 1)):
        left = Fraction(velocity[j]) * Fraction(guide[k])
        right = Fraction(velocity[k]) * Fraction(guide[j])
        exact_rate.append(left - right)
        rate.append(float(Fraction(float(left)) - Fraction(float(right))))
    owners = case["n"] ** 3
    copy_snapshot(stream.line, 0, owners, 0.)
    reconstruction = evolution_profile(case) in FACE_RECONSTRUCTIONS
    offset = [0.] * 3
    elapsed = Fraction(0)
    time = 0.
    step = 0
    maximum_drift = 0.
    maximum_roundoff = Fraction(0)
    cap = END / case["cap_count"]
    field_scale = math.hypot(1., AMPLITUDE)
    while time < END:
        step += 1
        predictor, corrector = [
            read_stage(stream.line().split(), step, label, time, cap, END)
            for label in (b"predictor", b"corrector")
        ]
        require(predictor[:4] == corrector[:4], "one accepted clock for both gauge samples")
        dt = Fraction(corrector[2])
        elapsed += dt
        # The constant gauge is advanced once per accepted step. Evaluate each
        # binary64 multiply and add by independently rounding the exact rational.
        offset = [float(Fraction(value) + Fraction(float(dt * Fraction(component))))
                  for value, component in zip(offset, rate)]
        for stage in (predictor, corrector):
            require(stage[20:23] == offset, "incorrect constant gauge update at step " + str(step))
            drift = math.dist(stage[14:17], GUIDE) / field_scale
            require(drift <= MEAN_LIMIT, "periodic mean field out of tolerance at step " + str(step))
            maximum_drift = max(maximum_drift, drift)
            maximum_roundoff = max(maximum_roundoff,
                                   *(abs(Fraction(value) - elapsed * component)
                                     for value, component in zip(stage[20:23], exact_rate)))
        if reconstruction:
            fallback = stream.line().split()
            require(len(fallback) == 4 and fallback[:2] == [b"FACE_RECONSTRUCTION", str(step).encode()]
                    and all(word.isdigit() for word in fallback[2:]), "complete face reconstruction counts")
        time = corrector[1]
    copy_snapshot(stream.line, step, owners, END)
    stream.finish(native)
    return dict(schema="m2c-c02-constant-gauge-audit-v1", case=case, accepted_steps=step,
                checked_stages=2 * step, native_sha256=stream.hash.hexdigest(), reference_velocity=velocity,
                guide_field=guide, offset_rate=rate, final_offset=offset,
                max_absolute_offset_roundoff=float(maximum_roundoff), max_normalized_mean_drift=maximum_drift,
                passed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("native_receipt", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    with gzip.open(args.trace, "rb") as stream:
        result = audit(stream, read(args.native_receipt))
    with args.report.open("x") as out:
        json.dump(result, out, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    main()
