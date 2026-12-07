"""Compare a timed-out 8³ wave prefix with the indexed full-period replay."""
import argparse
import gzip
import json
import math
from pathlib import Path

from oblique_wave import AMPLITUDE, END, GUIDE
from review_evolution import BUDGET_LIMIT, LOCAL_LIMIT, MEAN_LIMIT, header, maximum, number, read_stage, require, sha


def initial_snapshot(raw, case):
    head, snapshot, tail = raw.split(b"\n", 2)
    scales = header(head, case, {"standing": 1, "travelling": 0}[case["wave"]])
    fields = snapshot.split()
    require(len(fields) == 5 and fields[:3] == [b"SNAPSHOT", b"0", b"512"]
            and int(fields[3]) > 0 and number(fields[4]) == 0., "registered jittered initialization")
    delimiter = b"\nEND_SNAPSHOT 0\n"
    initial, stages = tail.split(delimiter, 1)
    return head, snapshot, scales, initial.splitlines(), stages


def compare_initial(old_initial, new_initial):
    require(len(old_initial) == len(new_initial), "initial record count changed")
    max_field = max_gas = max_analytic_gas = 0.
    cells = faces = changed_cells = 0
    for before, after in zip(old_initial, new_initial):
        x, y = before.split(), after.split()
        if x[0] == b"POLYGON":
            require(before == after, "initial polygon, incidence, or vertices changed")
            faces += 1
            continue
        require(len(x) == len(y) == 40 and x[0] == b"CELL" and x[:12] == y[:12],
                "initial cell IDs, windings and geometry")
        volume = number(x[11])
        a, b = list(map(number, x[12:])), list(map(number, y[12:]))
        require(volume > 0. and all(min(row[0], row[12], row[13]) > 0. for row in (a, b)),
                "positive cell volume and gas")
        max_gas = max(max_gas, maximum(a[:5], b[:5]) / volume)
        max_analytic_gas = max(max_analytic_gas, maximum(a[14:19], b[14:19]) / volume)
        max_field = max(max_field, maximum(a[5:14], b[5:14]), maximum(a[19:], b[19:]))
        changed_cells += before != after
        cells += 1
    require(cells == 512 and all(error <= LOCAL_LIMIT for error in (max_gas, max_analytic_gas, max_field)),
            "initial gas or fields differ beyond the registered local bound")
    return dict(cells=cells, outward_polygons=faces, changed_cells=changed_cells,
                max_conserved_per_volume_difference=max_gas,
                max_exact_reference_conserved_per_volume_difference=max_analytic_gas,
                max_field_pressure_density_and_divergence_difference=max_field)


def compare_stages(old_tail, new_tail, scales, count):
    rows = old_tail[:old_tail.rfind(b"\n") + 1].splitlines()
    require(rows, "the timeout retained no complete stages")
    replay = new_tail.splitlines()
    require(len(replay) >= len(rows), "the replay is missing original stages")
    start = end = max_scaled_gas = max_stage = 0.
    changed_solves = 0
    for i, (before, after) in enumerate(zip(rows, replay)):
        stage = b"corrector" if i % 2 else b"predictor"
        step = 1 + i // 2
        x, y = before.split(), after.split()
        a = read_stage(x, step, stage, start, END / count, END)
        b = read_stage(y, step, stage, start, END / count, END)
        require(x[4:9] == y[4:9] and x[9:12] == y[9:12],
                "the prefix changed stage clock, exchanges or auxiliary winding")
        for row in (a, b):
            require(min(row[7:9]) > 0 and row[5] <= 1e-9 and row[6] <= 1e-12
                    and math.dist(row[14:17], GUIDE) <= MEAN_LIMIT * math.hypot(1., AMPLITUDE),
                    "the matched stages must satisfy the physical replay bounds")
        max_scaled_gas = max(max_scaled_gas, max(abs(q - r) / s
                                                for q, r, s in zip(a[9:14], b[9:14], scales)))
        max_stage = max(max_stage, maximum(a[3:9], b[3:9]), maximum(a[14:], b[14:]))
        changed_solves += x[3] != y[3]
        if i % 2:
            require(a[1] == end, "predictor and corrector disagree on the interval")
            start = end
        else:
            end = a[1]
    require(max_scaled_gas <= BUDGET_LIMIT and max_stage <= LOCAL_LIMIT,
            "the matched stage records differ beyond the registered bounds")
    return dict(stages=len(rows), largest_matched_time=end, max_scaled_conserved_difference=max_scaled_gas,
                max_stage_diagnostic_difference=max_stage, different_solver_iteration_counts=changed_solves)


def read_native(path, label):
    receipt = json.loads((path / (label + ".json")).read_bytes())
    raw = gzip.decompress((path / (label + ".gz")).read_bytes())
    require(sha(raw) == receipt["stdout_sha256"] and len(raw) == receipt["native_stdout_bytes"],
            "native trace matches its original output receipt")
    return receipt, raw


def review(path):
    old, before = read_native(path, "old")
    new, after = read_native(path, "new")
    case = old["case"]
    require(old["returncode"] is None and old["timed_out"] is True
            and new["returncode"] == 0 and new["timed_out"] is False
            and case["n"] == 8 and case["mesh"] == "jitter"
            and case["motion"] in ("fixed", "rigid") and case["cap_count"] in (128, 256)
            and set(case) == set(new["case"])
            and all(value == new["case"][key] for key, value in case.items() if key not in {"source", "build", "binary"}),
            "matched jittered timeout and full-period replay")
    endpoint = json.loads((path / "endpoint.json").read_bytes())
    require(endpoint["schema"] == "m2c-full-period-wave-v1" and endpoint["passed"] is True
            and all(endpoint["checks"].values()) and endpoint["case"] == new["case"]
            and endpoint["raw_sha256"] == new["stdout_sha256"] and endpoint["final"]["time"] == END,
            "the indexed replay has a passing independent full-period endpoint")
    a, sa, scales, old_initial, old_tail = initial_snapshot(before, case)
    b, sb, _, new_initial, new_tail = initial_snapshot(after, new["case"])
    require(a == b and sa == sb, "identical wave header and initial face inventory")
    initial = compare_initial(old_initial, new_initial)
    require(initial["outward_polygons"] == 2 * int(sa.split()[3]), "two initial incidences per shared face")
    stages = compare_stages(old_tail, new_tail, scales, case["cap_count"])
    return dict(schema="m2c-indexed-jitter-prefix-v1", passed=True, case=new["case"],
                original_sha256=old["stdout_sha256"], replay_sha256=new["stdout_sha256"],
                independently_reviewed_replay=endpoint["workflow"],
                identical_original_prefix=after.startswith(before[:before.rfind(b"\n") + 1]),
                initial=initial, stages=stages)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    measured = review(args.inputs)
    with args.output.open("x") as stream:
        json.dump(measured, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
