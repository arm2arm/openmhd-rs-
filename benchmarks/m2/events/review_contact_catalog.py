"""Reduce the original 69-site face-contact measurements, including a failed calibration."""

import argparse
import json
import math
from collections import Counter, defaultdict
from itertools import permutations, product
from pathlib import Path

from review_plane_catalog import need, verified_cases

PILOT = "p-28-1-012"


def arguments(p):
    words = [
        "periodic" if p["periodic"] else "bounded",
        p["dt"],
        *p["anchor"],
        *p["width"],
        str(len(p["sites"])),
    ]
    for site in p["sites"]:
        words.extend(
            [
                site["id"],
                *site["position"],
                *site["velocity"],
                *map(str, site["winding"]),
            ]
        )
    return words


def verify(native, originals):
    idx, ref, measured, workflows = verified_cases(
        native,
        originals,
        schema="m2c-kinetic-contact-packet-v1",
        integration="kinetic_contact3",
        executable="kinetic-contact3",
        arguments=arguments,
        memory="4Gi",
        pilot=PILOT,
    )
    n = len(measured)
    pilot = idx["calibration"]["passed"]
    groups = defaultdict(dict)
    maxima = {"corner": 0.0, "normal": 0.0, "area_relative": 0.0}
    failures = {}
    contributions = Counter()
    for key, (p, r) in sorted(measured.items()):
        coordinate = (p["periodic"], p["epsilon_exponent"], p["centre_shift_1024"])
        perm = tuple(p["permutation"])
        need(
            (r["periodic"], r["depth"], r["shift"]) == coordinate
            and tuple(r["axes"]) == perm
            and r["schema"] == "m2c-dyadic-face-comparison-v1"
            and perm not in groups[coordinate],
            key + " path identity",
        )
        stages = r["stages"]
        need(len(stages) == 7, key + " seven knots")
        times = tuple(s["tag"] for s in stages)
        need(
            times[0] == 0
            and times[-1] == 1 << 20
            and len(set(times)) == 7
            and times == tuple(sorted(times)),
            key + " ordered physical clock",
        )
        for i, s in enumerate(stages):
            need(s["positive"] is (2 <= i <= 4), key + " expected exact face presence")
            if s["failures"]:
                failures.setdefault(key, []).append(
                    {"tag": s["tag"], "errors": s["failures"]}
                )
                contributions.update(s["failures"])
        need(
            r["passed"] is (key not in failures)
            and r["passed"] is ref["paths"][key]["passed"],
            key + " consistent verdict",
        )
        groups[coordinate][perm] = times
        errors = r["maximum_backend_errors"]
        need(set(errors) == set(maxima), key + " metric names")
        for name, val in errors.items():
            need(math.isfinite(val) and val >= 0, key + " finite metric")
            maxima[name] = max(maxima[name], val)
    mismatches = []
    if pilot:
        need(
            n == 108
            and set(groups) == set(product([False, True], [9, 16, 28], [-1, 0, 1])),
            "full released family",
        )
        for key, rows in sorted(groups.items()):
            need(set(rows) == set(permutations(range(3))), "six permutations")
            if len(set(rows.values())) != 1:
                mismatches.append(list(key))
    else:
        need(
            set(measured) == {PILOT} and PILOT in failures,
            "calibration failure retained at its original scope",
        )
    return {
        "schema": "m2c-dyadic-face-catalog-v1",
        "source": idx["source"],
        "reference": ref["revision"],
        "passed": pilot and n == 108 and not failures and not mismatches,
        "calibration": idx["calibration"],
        "paths_acquired": n,
        "registered_paths": 108,
        "controls": len(idx["controls"]),
        "original_workflows": workflows,
        "path_stage_pairs": 7 * n,
        "positive_path_stage_pairs": 3 * n,
        "empty_path_stage_pairs": 4 * n,
        "maximum_reported_backend_errors": maxima,
        "permutation_mismatches": mismatches,
        "failed_stages": failures,
        "failure_counts": dict(contributions),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ["native", "originals", "summary"]:
        p.add_argument(name, type=Path)
    a = p.parse_args()
    a.summary.write_text(
        json.dumps(
            verify(a.native, a.originals), indent=2, sort_keys=True, allow_nan=False
        )
        + "\n"
    )
