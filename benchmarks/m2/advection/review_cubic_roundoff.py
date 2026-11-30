"""Evaluate the separate F01 Cartesian Fourier-null diagnostic."""

import argparse
import json
import sys
from pathlib import Path

from audit_cubic_divergence import audit
from reduce_evolution import need, reduce

TRANSPORT = "low-dissipation-point-v1"
SCHEMA = "openmhd-f01-cartesian-roundoff-v1"
CENTERED = ("cell_ls", "face_mean")


def review(directory):
    audit_result = audit(directory, transport=TRANSPORT)
    original = reduce(directory, transport=TRANSPORT)
    levels = audit_result["levels"]
    motion, mesh, mean = audit_result["family"]
    need(mesh == "regular" and motion in ("fixed", "comoving") and mean in ("zero", "imposed"),
         "registered Cartesian diagnostic family")
    need(tuple(original["family"]) == tuple(audit_result["family"])
         and original["source"] == audit_result["source"] and original["protocol"] == audit_result["protocol"]
         and [r["uuid"] for r in original["levels"]] == [r["uuid"] for r in levels]
         and original["strict_divergence_decrease"] == audit_result["strict_divergence_decrease"],
         "identical three original crossings and diagnostic measurements")

    centered_budget = all(
        max(r["native_rms"][k], r["independent_rms"][k]) <= r["static_comparison_budget"]
        for r in levels for k in CENTERED
    )
    mixed_wave_convergence = all(
        a > b for lo, hi in zip(levels, levels[1:])
        for a, b in zip(lo["mixed_wave_rms"], hi["mixed_wave_rms"])
    )
    checks = {
        "original_individual_cases": all(r["complete"] is True and r["passed"] is True for r in original["levels"]),
        "original_field_and_mean": original["field_passed"] is True and original["mean_passed"] is True,
        "centered_fourier_null": centered_budget,
        "evolved_fourier_support": all(
            r["relative_off_mode_potential_l2"] <= 128 * sys.float_info.epsilon for r in levels
        ),
        "limited_face_strict_refinement": original["strict_divergence_decrease"]["face_limited"] is True,
        "nonzero_controls_detected": audit_result["controls_detected"] is True,
        "unequal_wave_strict_refinement": mixed_wave_convergence,
    }
    return dict(schema=SCHEMA, original=original, audit=audit_result, checks=checks, passed=all(checks.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.directory), sort_keys=True, indent=2, allow_nan=False))
