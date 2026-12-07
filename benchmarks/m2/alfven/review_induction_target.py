"""Compare direct induction targets on the matched jittered standing-wave cells."""

import argparse
import json
import math
from pathlib import Path

from diagnose_harmonic import dot, transverse
from evolution_inputs import COMPACT_RESIDUAL_CORRECTION, require, sha, velocity_words
from oblique_wave import AMPLITUDE, GUIDE, K
from review_induction_rates import rate_fit
from review_initial import LOCAL_LIMIT, number


MODE = "induction-target-analytic-field-v1"


def measure(previous, comparison, motion):
    baseline, direct = (body.splitlines() for body in (previous, comparison))
    case = [b"Standing", b"4096", b"2"]
    profile = COMPACT_RESIDUAL_CORRECTION.encode()
    require(len(baseline) == 4099 and len(direct) == 4098, "one record per registered owner")
    require(baseline[0].split() == [b"m2c-oblique-induction-" + profile, *case]
            and direct[0].split() == [b"m2c-oblique-" + MODE.encode(), *case],
            "matched mesh size, wave and thread count")
    scales = baseline[1].split()
    require(len(scales) == 5 and scales[0] == b"SCALES" and number(scales[2]) == 0.,
            "baseline time zero")
    fallback = baseline[2].split()
    control = direct[1].split()
    require(len(fallback) == 2 and fallback[0] == b"FACE_RECONSTRUCTION"
            and len(control) == 4 and control[0] == b"TARGET_CONTROL"
            and fallback[1] == control[1] and all(x.isdigit() for x in control[1:3]),
            "reproduced baseline face reconstruction")
    pressure = number(control[3])
    require(0. <= pressure <= 1e-12, "matched initial material pressure")

    stored_rates, analytic_rates, distances, volumes = [], [], [], []
    max_difference = 0.
    different_words = 0
    owners = set()
    for old_line, new_line in zip(baseline[3:], direct[2:]):
        old, new = old_line.split(), new_line.split()
        require(len(old) == 24 and len(new) == 18
                and old[0] == b"RATE_CELL" and new[0] == b"TARGET_CELL"
                and old[1:12] == new[1:12] and new[1] not in owners,
                "same unique owner, geometry and initial fields")
        owners.add(new[1])
        values = list(map(number, new[2:]))
        volume, stored, analytic = values[0], values[4:7], values[7:10]
        require(volume > 0., "positive volume")
        volumes.append(volume)
        distances.append(volume * math.dist(stored, analytic))
        reference = transverse([b - guide for b, guide in zip(analytic, GUIDE)])
        before, after = values[10:13], values[13:16]
        for word, baseline_word in zip(new[12:15], old[21:24]):
            max_difference = max(max_difference, abs(number(word) - number(baseline_word)))
            different_words += int(word != baseline_word)
        stored_rates.append((volume, transverse(before), reference, dot(before, GUIDE)))
        analytic_rates.append((volume, transverse(after), reference, dot(after, GUIDE)))

    require(max_difference <= LOCAL_LIMIT, "stored-field target agrees with the published baseline")
    motion_velocity = map(float, velocity_words(motion, (0., 0., 0.)).split())
    ideal_phase_rate = math.tau * dot(K, motion_velocity)
    fits = {"stored": rate_fit(stored_rates), "analytic": rate_fit(analytic_rates)}
    for values in fits.values():
        values["phase_rate_error"] = values["phase_rate"] - ideal_phase_rate
    return {
        "cells": len(owners),
        "motion": motion,
        "reference": "analytic-cell-mean-transverse-field",
        "ideal_phase_rate": ideal_phase_rate,
        "initial_field_l1_over_amplitude": math.fsum(distances) / (math.fsum(volumes) * AMPLITUDE),
        "stored_target_max_baseline_difference": max_difference,
        "stored_target_words_differing_from_baseline": different_words,
        "max_pressure_difference": pressure,
        "face_fallbacks": {"stored": int(control[1]), "analytic": int(control[2])},
        "rates": fits,
        "previous_sha256": sha(previous),
        "comparison_sha256": sha(comparison),
        "full_period_evaluated": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("motion", choices=("fixed", "rigid"))
    parser.add_argument("previous", type=Path)
    parser.add_argument("comparison", type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.previous.read_bytes(), args.comparison.read_bytes(), args.motion),
                     indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
