"""Reproduce the two closed standing reviews with one time-ordered reader."""

import argparse
import json
import os
from pathlib import Path
import shutil
import time

from advance_slurm_checkpoint_window import read, verify_inputs, verify_pair_report, write
from checkpoint_pair_data import file_pin
from review_checkpoint_capture import replay_group
from review_initial import require
from slurm_checkpoint_window_pair import reviewed_window


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("stage", type=Path)
    parser.add_argument("scratch", type=Path)
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    stage = args.stage
    plan = read(stage / "plan.json")
    require([run["job"] for run in plan["runs"]] == ["492", "545"], "original reviewed standing allocations")
    closed = [reviewed_window(args.campaign, run) for run in plan["runs"]]
    c, f = closed
    comparison = read(stage / "original-comparison.json")
    require(c[2]["clock"] == f[2]["clock"], "same previously certified clock")
    verify_pair_report(comparison, [8, 9], [258, 514], c[2]["clock"]["ticks"], dict(coarse=c[3], fine=f[3]))
    readers = read(stage / "readers.json")
    workers = 2
    selections = []
    for run, (_, native, review, _) in zip(plan["runs"], closed):
        source = args.campaign / run["directory"]
        verify_inputs(source)
        old_inputs = source / "input"
        verified = read(source / "output/verified.json")
        previous = read(old_inputs / "review-plan.json")
        require(file_pin(old_inputs / "case.json") == previous["case"]
                and file_pin(old_inputs / "catalog.txt") == previous["catalog"]
                and file_pin(old_inputs / "parent.bin") == previous["parent"]["checkpoint"]
                and file_pin(old_inputs / "parent-review.json") == previous["parent"]["review"]
                and verified["workflow"] == review["workflow"] == native["workflow"],
                "original case, prescribed catalog, parent and compressed native origin")
        if args.preflight:
            continue
        root = args.scratch / run["job"]
        root.mkdir()
        for name in ("case.json", "catalog.txt", "parent.bin", "parent-review.json"):
            shutil.copyfile(old_inputs / name, root / name)
        for name in ("checkpoint.json", "checkpoint.bin", "result.json"):
            shutil.copyfile(source / "output" / name, root / name)
        (root / "stdout.gz").symlink_to(source / "output/stdout.gz")
        for name, identity in readers.items():
            path = stage / name
            require(file_pin(path) == identity, "staged reviewer identity")
            shutil.copyfile(path, root / name)
        revised = dict(previous, workers=workers, readers=readers)
        write(root / "review-plan.json", revised)
        selections.append((root, revised))
    if args.preflight:
        print(json.dumps(dict(jobs=[run["job"] for run in plan["runs"]], native_executed=False,
                              known_comparison="547", ready=True, workers=workers), sort_keys=True))
        return
    require(len(os.sched_getaffinity(0)) == workers and os.environ["SLURM_CPUS_PER_TASK"] == str(workers),
            "registered bounded two-worker replay")
    start = time.monotonic()
    measured = replay_group(selections, compressed=True)
    elapsed = time.monotonic() - start
    expected_metadata = {"schema", "passed", "whole_C02", "workflow", "review_seconds", "input_plan_sha256"}
    results = []
    out = stage / "output"
    out.mkdir()
    for run, (_, _, prior, _), (report, parts) in zip(plan["runs"], closed, measured):
        expected = {key: value for key, value in prior.items() if key not in expected_metadata}
        # Compare canonical encodings, including numeric types and signed zero.
        actual_fields = {key: json.dumps(value, sort_keys=True, allow_nan=False) for key, value in report.items()}
        expected_fields = {key: json.dumps(value, sort_keys=True, allow_nan=False) for key, value in expected.items()}
        different = sorted(key for key in actual_fields.keys() | expected_fields.keys()
                           if actual_fields.get(key) != expected_fields.get(key))
        require(not different, "per-case physical report differs at " + ", ".join(different))
        require(report["pair_records"] == parts["pair_records"] == prior["pair_records"],
                "the complete original compact face-and-time records")
        path = out / (run["job"] + "-review.json")
        write(path, report)
        results.append(dict(original=run["job"], states=report["intervals"]+1, report=file_pin(path),
                            pair_records=report["pair_records"], identical=True))
    write(out / "receipt.json", dict(job=os.environ["SLURM_JOB_ID"], workers=workers,
          native_execution=False, same_original_comparison=file_pin(stage/"original-comparison.json"),
          same_per_case_reports=True, same_pair_records=True, wall_seconds=elapsed, results=results))


if __name__ == "__main__":
    main()
