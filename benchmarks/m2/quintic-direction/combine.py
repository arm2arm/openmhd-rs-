"""Verify the sealed row inventory and combine the two resolutions."""
import argparse
from fractions import Fraction
import json
import math
from pathlib import Path

from direction import VERTICES, bound
from joint import TOL
from m2c_localized_refinement import B_SCALE
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require


def paired(rows):
    a, b = rows
    require([r["seal"]["n"] for r in rows] == [8, 16] and a["seal"]["family"] == b["seal"]["family"]
            and a["observer"] == b["observer"] and "axial_with_reference" not in a, "paired levels")
    fixed = {}
    for key in (*VERTICES, "interior"):
        first, last = (r["fixed"][key] for r in rows)
        changes = {op: last["rms"][op] - first["rms"][op] for op in DIVERGENCES}
        both = first["within_cubic_l1"] and last["within_cubic_l1"]
        fixed[key] = dict(raw_rms_change=changes, both_l1=both,
                          adjacent_order=math.log2(first["physical_l1"]/last["physical_l1"]),
                          all_gates=both and all(x < 0 for x in changes.values()))
    limits = {}
    for op in DIVERGENCES[:2]:
        matrices = [r["signed_grams"][op] for r in rows]
        for matrix, row in zip(matrices, rows):
            for i, key in enumerate(VERTICES):
                require(abs(float(Fraction(matrix[i][i]))-row["fixed"][key]["rms"][op]**2) <= TOL,
                        "Gram diagonal differs from native RMS")
        limits[op] = bound(*matrices, B_SCALE*TOL)
    return dict(levels=rows, comparisons=fixed, linear_minima=limits,
                fixed_blend_excluded=any(m["excludes_decrease"] for m in limits.values()))


def combine(path):
    groups = {}
    decisions = []
    aligned = True
    for family in MONOMIALS:
        rows = [json.loads((path/f"{family}-n{n}.json").read_bytes()) for n in (8, 16)]
        require(all(r["seal"]["family"] == family for r in rows), "family identity")
        groups[family] = paired(rows)
        decisions.extend(r["screened_prediction"] for r in rows)
        decisions.append(rows[-1]["axial_with_reference"]["prediction"])
        for r in rows:
            cosine = r["region_cosines"]["all"]["quintic"]
            aligned = aligned and cosine is not None and cosine > 0.
    require(len(decisions) == 6, "six decision directions")
    counts = {key: sum(test[key]["same_sign"] for test in decisions) for key in ("slope", "finite")}
    return dict(families=groups, all_cosines_positive=aligned, correct_signs=counts,
                proxy_eligible=aligned and counts["slope"] == 6, vertex_order=VERTICES)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    result = combine(cli.parse_args().directory)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
