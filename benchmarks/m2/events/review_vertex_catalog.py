"""Verify original triangular support certificates, independent comparisons and coverage."""

import argparse
import json
from collections import Counter, defaultdict
from itertools import permutations
from pathlib import Path

from review_plane_catalog import args_for, need, verified_cases


def verify(native, originals):
    idx, ref, measured, workflows = verified_cases(
        native,
        originals,
        schema="m2c-kinetic-vertex-packet-v1",
        integration="kinetic_vertex3",
        executable="kinetic-vertex3",
        arguments=lambda p: args_for(p, inventory=False),
        memory="4Gi",
        pilot="p-28-1-012",
        controls=17,
        helpers=("review_contact_path.py", "review_plane_path.py"),
        original_certificate=True,
    )
    totals = {k: Counter() for k in ("bounded", "periodic")}
    grouped = defaultdict(dict)
    for key, (p, r) in measured.items():
        group = (p["periodic"], p["epsilon_exponent"], p["centre_shift_1024"])
        axes = tuple(p["permutation"])
        need(
            r["passed"]
            and r["schema"] == "m2c-triangular-support-comparison-v1"
            and (r["periodic"], r["depth"], r["shift"]) == group
            and tuple(r["axes"]) == axes,
            key + " original family coordinate",
        )
        owners = r["owners"]
        need(
            [c["owner"] for c in owners] == [x["id"] for x in p["sites"][3:5]]
            and owners[0]["brackets"] == owners[1]["brackets"]
            and owners[0]["sign"] == -owners[1]["sign"]
            and abs(owners[0]["sign"]) == 1,
            key + " chart pair",
        )
        name = "periodic" if p["periodic"] else "bounded"
        counts = totals[name]
        counts["paths"] += 1
        for c in owners:
            need(
                c["guards"] == 3 * (c["planes"] - 4)
                and c["polynomial_checks"] == 1 + 3 * (4 + c["planes"])
                and (c["planes"] > 26 if p["periodic"] else c["planes"] == 74),
                key + " complete guard and determinant sets",
            )
            counts["owners"] += 1
            counts["plane_rows"] += c["planes"]
            counts["strict_vertex_guard_checks"] += c["guards"]
            counts["polynomials_checked"] += c["polynomial_checks"]
        need(axes not in grouped[group], key + " unique axes")
        grouped[group][axes] = (owners[0]["brackets"], [c["planes"] for c in owners])
    complete = len(measured) == 108
    if complete:
        need(
            len(grouped) == 18
            and all(
                set(g) == set(permutations(range(3)))
                and len({tuple(b) for b, _ in g.values()}) == 1
                and len({tuple(p) for _, p in g.values()}) == 1
                for g in grouped.values()
            ),
            "complete permutation-invariant contact widths and inventories",
        )
    return {
        "schema": "m2c-triangular-support-family-v1",
        "passed": complete,
        "source": idx["source"],
        "review": ref["revision"],
        "native_and_path_review_workflows": workflows,
        "original_paths": len(measured),
        "permutation_groups": len(grouped),
        "controls": len(idx["test_ids"]),
        "counts": {k: dict(v) for k, v in totals.items()},
        "groups": [
            {
                "periodic": p,
                "depth": d,
                "shift": s,
                "brackets": next(iter(g.values()))[0],
                "planes_by_owner": next(iter(g.values()))[1],
                "axes": len(g),
            }
            for (p, d, s), g in sorted(grouped.items())
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("native", "originals", "summary"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    args.summary.write_text(
        json.dumps(
            verify(args.native, args.originals),
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
        + "\n"
    )
