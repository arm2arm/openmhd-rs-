"""Apply the frozen F02 ladder rule to one C03 field-advection ladder.

For one field and one frame, the 8^3, 16^3 and 32^3 endpoints are compared
with the independent F02 enclosure of the translated analytic cell averages at
t = 1. A rigid-rest endpoint is evaluated in its own chart, shifted by u*T.
The vector L1 error intervals then pass through ``ladder_trend`` unchanged.
Divergence and gas diagnostics are reported only. Run with
``benchmarks/m2/c03``, ``benchmarks/m2/alfven``, ``benchmarks/m2/advection``,
``scripts`` and ``reana`` on ``PYTHONPATH``.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from c03_run import canonical_index, final_cells, load_run
from compact_diagnostics import ladder_trend, magnetic_error
from f02_targets import intervals
from review_c03_projected_initial import MOTIONS, projected_model
from review_initial import LOCAL_LIMIT, require


SCHEMA = "openmhd-c03-field-advection-ladder-v1"
LADDER = (8, 16, 32)
FRAMES = ("fixed", "rigid-rest")


def endpoint_error(folder, field, motion):
    case, report = load_run(folder)
    n = case["n"]
    fixture = f"c03-field-advection-v1:{field}"
    _, end, scale, *_ = projected_model(fixture)
    require(case["fixture"] == fixture and case["motion"] == motion and case["end"] == end,
            "registered field, frame and endpoint")
    cells, time = final_cells(folder, n)
    require(time == end, "final snapshot at the frozen endpoint")
    magnetic, volumes = np.empty((n**3, 3)), np.empty(n**3)
    h = 1 / n
    for owner, cell in cells.items():
        i = canonical_index(owner, n)
        center = tuple((k + .5) * h for k in (i % n, i // n % n, i // n**2))
        # Fixed and rest-frame meshes do not move in their evolved chart.
        require(tuple(cell["position"]) == center and cell["winding"] == (0, 0, 0)
                and abs(cell["volume"] - h**3) <= LOCAL_LIMIT * h**3, "registered Cartesian endpoint cell")
        magnetic[i], volumes[i] = cell["magnetic"], cell["volume"]
    velocity = MOTIONS[motion][0]
    shift = tuple(u * end for u in velocity)
    lower, upper, info = intervals(field, n, end, shift)
    error = magnetic_error(magnetic, lower, upper, volumes)
    physical = report["physical"]
    misfit = physical["initial"]
    # The t=0 projection misfit bounds what E_n can say about transport alone.
    initial = dict(target_l1=misfit["target_l1_over_scale"] * scale,
                   target_l1_over_scale=misfit["target_l1_over_scale"],
                   max_target_deviation_over_scale=misfit["max_target_deviation_over_scale"])
    return dict(n=n, case=case, trace_sha256=report["sha256"], chart_shift=list(shift), evaluator=info,
                initial_projection_misfit=initial,
                l1_error_interval=error, l1_error_interval_over_scale=[e / scale for e in error],
                stitched_physical_passed=physical["passed"], stages=physical["stages"],
                divergence_reported=physical["endpoint"]["dimensionless_divergence_rms"])


def review(field, motion, folders):
    require(field in ("sphere", "tube_z") and motion in FRAMES and len(folders) == len(LADDER),
            "a registered field, frame and three-level ladder")
    rows = [endpoint_error(folder, field, motion) for folder in folders]
    require([row["n"] for row in rows] == list(LADDER), "the frozen 8^3, 16^3, 32^3 ladder in order")
    require(len({row["case"]["program_sha256"] for row in rows}) == 1, "one executable across the ladder")
    trend = ladder_trend([row["l1_error_interval"] for row in rows], field)
    physical = all(row["stitched_physical_passed"] for row in rows)
    return dict(schema=SCHEMA, field=field, motion=motion, levels=rows, trend=trend,
                stitched_physical_passed=physical, passed=physical and trend["passed"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("field", choices=("sphere", "tube_z"))
    parser.add_argument("motion", choices=FRAMES)
    parser.add_argument("output", type=Path)
    parser.add_argument("runs", nargs=3, type=Path, help="8^3, 16^3 and 32^3 run directories")
    args = parser.parse_args()
    result = review(args.field, args.motion, args.runs)
    with args.output.open("x") as stream:
        json.dump(result, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
