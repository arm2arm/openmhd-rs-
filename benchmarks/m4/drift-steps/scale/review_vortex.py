"""Replay both 64³ event histories and all three frozen common-grid comparisons."""
import gzip
import json
import math
from pathlib import Path
import tempfile

import numpy as np

from compare_vortex import C03, FIXTURE, FREEZE, ROOT, SOURCE, digest, require, table
from case import values
from continue_local import SIZE, events, measure
from review_c03_fields import check_fields
from review_prefix import ARCHIVE, review, sha

DATA = ARCHIVE.parent / "vortex-64"
PAIRS = {"local_ct": ("local", "ct"), "local_global": ("local", "shared"),
         "global_ct": ("shared", "ct")}


def clocks(frame, prefix, saved, report):
    review(frame, prefix)
    progress = saved["progress"]
    pre = prefix["preflight"]
    require(progress["config"] == pre["config"] and progress["segments"][0] == prefix["segment"],
            "registered continuation")
    previous, first, parent = "direct", 16, pre["commands"][0]["checkpoint"]
    rows = []
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "trace"
        path.write_text(prefix["logs"]["direct.trace"])
        require(not events(path, rows) and len(rows) == first, "first checkpoint")
        segments = progress["segments"]
        for i, (segment, part) in enumerate(zip(segments, saved["records"], strict=True)):
            name = f"checkpoint-{i:04d}"
            final = i == len(segments)-1
            require(segment["args"] == ["./driver", "--projected-initial-v1",
                    "--cartesian-drift-hlld-v1", "--mhd-local-steps-v1", "resume", FIXTURE,
                    "64", "32", frame, "1.0", "384", str(SIZE), previous, name], "command")
            trace, log = part["events"], part["log"]
            path.write_text(trace)
            require(not events(path, rows) and (final or sha(trace) == segment["trace"]),
                    "clock records")
            timer, notice = log.splitlines()
            mark = notice.split()
            require(sha(log) == segment["log"] and timer.split()[0] == "M4_TIMING"
                    and 0 < float(timer.split()[1]) == segment["solver_seconds"]
                    and len(mark) == 7 and int(mark[4]) > 0
                    and mark[:4] == ["LOCAL_CHECKPOINT", str(first), str(len(rows)), str(int(final))]
                    and mark[5:] == [segment["checkpoint"], parent], "segment receipt")
            require(segment["name"] == name and segment["parent"] == parent
                    and segment["first"] == first and segment["last"] == len(rows)
                    and segment["finished"] is final and 0 < len(rows)-first <= SIZE
                    and (final or len(rows)-first == SIZE)
                    and segment["time"] == values(rows[-1][17:18])[0], "ancestry or time")
            metrics = measure(rows, final)
            require(metrics == segment["metrics"], "cumulative clock diagnostics")
            previous, first, parent = name, len(rows), segment["checkpoint"]
    require(parent == saved["final_checkpoint"] == report["final_checkpoint"], "terminal digest")
    result = report["diagnostics"]
    renames = {"events": "through_event", "worst_budget": "budget", "max_projection": "projection",
               "syncs": "intervals", "cell_closes": "cells", "riemann_calls": "solves"}
    for field in ("min_density", "min_pressure", "mixed_intervals", "pending_peak", "posts",
                  "mixed_posts", "samples", "projections", *renames):
        require(result[field] == metrics[renames.get(field, field)], field)
    require(result["mixed_fraction"] == result["mixed_intervals"]/result["syncs"], "mixed fraction")
    return result


def compare(grid, report, gate):
    require(set(grid) == {"local", "shared", "ct"}, "grid inventory")
    for field in grid.values():
        check_fields(field, 16)
    for name in ("local", "shared"):
        coverage = report["local_coverage" if name == "local" else "global_coverage"]
        require(coverage["source_cells"] == 64**3 and coverage["target_cells"] == 16**3
                and coverage["exact_source_and_target_volume"]
                and coverage["max_native_volume_error"] <= 1e-12
                and max(coverage["normalized_conserved_error"]) <= 1e-10, "volume or budget")
        conserved = [math.fsum(grid[name][..., k].flat)/16**3 for k in range(5)]
        require(all(math.isclose(x, y, rel_tol=1e-12, abs_tol=1e-15)
                    for x, y in zip(conserved, coverage["projected_conserved"], strict=True)),
                "projected integrals")
    passed = True
    for group, (left, right) in PAIRS.items():
        scores = table(grid[left], grid[right], gate)
        require(scores.keys() == report[group].keys(), "field set")
        for field, score in scores.items():
            reference = report[group][field]
            require(math.isclose(score["value"], reference["value"], rel_tol=1e-12, abs_tol=1e-15)
                    and score["limit"] == reference["limit"] and score["passed"] == reference["passed"]
                    and reference["passed"] == (reference["value"] <= reference["limit"]),
                    group + " " + field)
            passed = passed and score["passed"]
    return passed


def main():
    index = json.loads((DATA / "index.json").read_bytes())
    require(index["source"] == SOURCE and index["freeze"] == FREEZE == digest(C03/"freeze_v1.json"),
            "solver or freeze")
    for name, expected in index["inputs"].items():
        require(digest(ROOT / name) == expected, name)
    freeze = json.loads((C03/"freeze_v1.json").read_bytes())
    gate = freeze["limits"]["accuracy"][FIXTURE]
    pin = freeze["reference_accuracy"]
    require(digest(ROOT / pin["path"]) == pin["sha256"], "reference lock")
    target = json.loads((ROOT / pin["path"]).read_bytes())["fixtures"][FIXTURE]["spatial"][-1]
    require(target["n"] == 128 and gate["comparison_n"] == 16, "resolution")
    initial = json.loads(gzip.decompress(ARCHIVE.read_bytes()))
    require(initial.keys() == index["charts"].keys() == {"fixed", "rigid-rest"}, "two charts")
    all_passed = True
    for frame, prefix in initial.items():
        folder = DATA / frame
        receipt = index["charts"][frame]
        for name in ("grids.npz", "clocks.json.gz", "comparison.json"):
            require(digest(folder/name) == receipt[name], "archive " + name)
        saved = json.loads(gzip.decompress((folder/"clocks.json.gz").read_bytes()))
        report = json.loads((folder/"comparison.json").read_bytes())
        require(report["frame"] == saved["frame"] == frame and report["local_evaluated"]
                and saved["fixture"] == FIXTURE and report["freeze"] == FREEZE
                and saved["ct128_sha256"] == target["compressed_table"]["sha256"]
                and saved["grids_sha256"] == receipt["grids.npz"]
                and saved["progress"]["preflight"] == receipt["preflight"]
                and sha(json.dumps(saved["progress"], indent=2)+"\n") == receipt["progress"],
                "run identity")
        for key in ("ct", "local_coverage", "global_coverage", "global_ct"):
            require(saved[key] == report[key], "native reduction " + key)
            if key != "local_coverage":
                require(report[key] == prefix["reference"][key], "reference " + key)
        diagnostics = clocks(frame, prefix, saved, report)
        with np.load(folder/"grids.npz", allow_pickle=False) as arrays:
            passed = compare(dict(arrays), report, gate)
        div = diagnostics["divergence"]
        require(div.keys() == {"cell_ls", "face_mean", "face_limited"}
                and all(0 <= x < math.inf for x in div.values()), "native divergence")
        passed = passed and div["face_limited"] <= 0.1
        require(report["passed"] == passed, "recorded verdict")
        print(frame, diagnostics["events"], "events,", diagnostics["mixed_intervals"], "mixed,",
              sum(r["passed"] for group in PAIRS for r in report[group].values()),
              "of 39 accuracy checks,", "pass" if passed else "fail")
        all_passed = all_passed and passed
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
