"""Read matched timing controls. Rates and projections are subsets of Heun time."""
import argparse
import csv
import json
from pathlib import Path
from statistics import median

from reduce import build_info, digest, outputs, read, require


def inspect(folder, build, reference):
    out, uid = outputs(folder)
    timing = read(out / "timing.json")
    case = read(folder / "stage/case.json")
    require(case == timing["case"] and all(case[k] == v for k, v in build.items())
            and case["reference"] == reference["build"]["source"] and case["flag"] == reference["flag"]
            and timing["reference_trace"] == reference["cases"]["vortex-n64-rigid"]["trace"],
            "one executable and registered 32-step comparison")
    plain, timed = timing["records"]
    require(plain["stdout"] == timed["stdout"] and plain["checkpoint"] == timed["checkpoint"]
            and timing["reference_match_except_team_size"] and timing["checkpoint_match_within_build"]
            and timing["timings_sha256"] == digest(out / "phases.csv"), "native and timing codes agree")
    with (out / "phases.csv").open() as stream:
        rows = [{k: int(v) for k, v in r.items()} for r in csv.DictReader(stream)]
    require([r["step"] for r in rows] == list(range(1, 33)), "one record per step")
    for row in rows:
        rolling = row["heun_ns"]
        rates = row["predictor_rates_ns"] + row["accepted_rates_ns"]
        screening = row["predictor_projection_ns"] + row["corrector_projection_ns"]
        mesh = row["path_ns"] + row["mesh_ns"] + row["operators_ns"]
        require(0 < rates + screening <= rolling and rolling + mesh <= row["total_ns"], "phase nesting")
        row.update(rates=rates, screening=screening, geometry=mesh, other_heun=rolling - rates - screening,
                   driver_and_cleanup=row["total_ns"] - rolling - mesh)
    # First step constructs the stationary sweeps. Use the subsequent 31 for throughput.
    rest = rows[1:]
    total = sum(v["total_ns"] for v in rest)
    percentages = {key: 100 * sum(v[key] for v in rest) / total
                   for key in ("rates", "screening", "geometry", "other_heun", "driver_and_cleanup")}
    return dict(workflow=uid, receipt=timing, first_seconds=rows[0]["total_ns"] / 1e9,
                mean_seconds=total / len(rest) / 1e9, median_seconds=median(v["total_ns"] for v in rest) / 1e9,
                percent=percentages)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("reference", type=Path)
    args = parser.parse_args()
    build = build_info(args.root / "compatible")
    reports = [inspect(item, build, read(args.reference)) for item in sorted(args.root.glob("phase-t*"))]
    require(len(reports) == len({row["workflow"] for row in reports}) == 3
            and {row["receipt"]["case"]["threads"] for row in reports} == {4, 8, 16}, "three team sizes")
    require(len({row["receipt"]["records"][0]["checkpoint"] for row in reports}) == 1, "same restart state")
    print(json.dumps(dict(schema="openmhd-c03-step-time-v1", build=build, reports=reports),
                     indent=2, allow_nan=False))
