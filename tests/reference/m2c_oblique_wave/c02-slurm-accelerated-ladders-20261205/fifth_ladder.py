"""Verify the fourth standing window and launch the next three refinements."""

import argparse
import json
import os
from pathlib import Path

from advance_slurm_checkpoint_window import (
    closed_parent, prepare, read, require, select, verify_inputs, verify_pair_report, write,
)
from checkpoint_pair_data import file_pin
from slurm_checkpoint_window_pair import compare_windows, invariant, reviewed_window


LEVELS = (8, 9, 10)
COUNTS = (258, 514, 1026)


def record_pair(root, plan_path, report_path, receipt_path):
    plan = read(plan_path)
    report = compare_windows(root, plan)
    with report_path.open("x") as stream:
        json.dump(report, stream, default=str, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    write(receipt_path, dict(job=os.environ["SLURM_JOB_ID"], plan=file_pin(plan_path),
                             report=file_pin(report_path), passed=report["passed"]))
    return 0 if report["passed"] else 1


def prior_selection(stage, campaign, jobs, *, preflight=False):
    plan = read(stage / "continuation.json")
    prior = stage / "prior"
    plan["comparison_jobs"] = ["547", jobs["prior-9-10"]] if jobs is not None else ["547", None]
    runs, finest, case = select(campaign, prior, plan, stage / "readers")
    lower_path = prior / "8-9-comparison.json"
    evidence = read(stage / "lower-closure.json")
    require(evidence["job"] == "547" and evidence["passed"] is True
            and evidence["bodies"]["8-9-comparison.json"] == file_pin(lower_path),
            "closed standing 258-to-514 comparison from job 547")
    coarse, middle = (reviewed_window(campaign, run) for run in runs[:2])
    lower_witnesses = dict(coarse=coarse[3], fine=middle[3])
    verify_pair_report(read(lower_path), [8, 9], [258, 514], coarse[2]["clock"]["ticks"], lower_witnesses)
    upper_path = prior / "9-10-comparison.json"
    upper_receipt = prior / "9-10-receipt.json"
    if preflight:
        require(not upper_receipt.exists() and not upper_path.exists() and not (stage / "windows").exists(),
                "fresh fifth-window release, awaiting the finer comparison")
        return dict(lower_job="547", lower_report=file_pin(lower_path),
                    upper_ready=False, prepared=False, levels=list(LEVELS))
    require(jobs is not None and upper_receipt.is_file() and upper_path.is_file(),
            "closed standing 514-to-1026 comparison required")
    receipt = read(upper_receipt)
    require(receipt == dict(job=jobs["prior-9-10"], plan=file_pin(prior / "9-10.json"),
                            report=file_pin(upper_path), passed=True),
            "exact successful original fifth-window prerequisite")
    return closed_parent(campaign, prior, plan, runs, finest, case), finest, case, plan


def prepare_windows(stage, campaign, jobs):
    parent, finest, case, plan = prior_selection(stage, campaign, jobs)
    work = stage / "windows"
    work.mkdir()
    plans = {}
    for level in LEVELS:
        target = work / str(level)
        prepare(target, finest, case, parent, plan, stage / "readers", level=level, review_workers=8)
        plans[str(level)] = file_pin(target / "inputs.sha256")
    write(work / "prepared.json", dict(parent=parent, plans=plans))


def prepared_run(stage, jobs, level):
    work = stage / "windows"
    closed = read(work / "prepared.json")
    parent = closed["parent"]
    require(parent["wave"] == "standing" and parent["window"] == 4 and parent["next_window"] == 5
            and [pair["job"] for pair in parent["pairs"]] == ["547", jobs["prior-9-10"]],
            "actual certified standing continuation")
    directory = work / str(level)
    manifest = file_pin(directory / "inputs.sha256")
    require(manifest == closed["plans"][str(level)], "exact prepared window manifest")
    verify_inputs(directory)
    case = read(directory / "input/case.json")
    retained = invariant(parent["previous_case"])
    retained.update(window=5, parent_sha256=parent["checkpoint"]["sha256"])
    require(case["event_level"] == level and invariant(case) == retained,
            "same standing wave, parent state and selected refinement level")
    return dict(level=level, intervals=COUNTS[LEVELS.index(level)], directory=str(level),
                job=jobs["window-" + str(level)], manifest=manifest,
                case=file_pin(directory / "input/case.json"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("phase")
    args = parser.parse_args()
    stage, campaign, phase = args.stage, args.campaign, args.phase
    if phase == "preflight":
        print(json.dumps(prior_selection(stage, campaign, None, preflight=True), sort_keys=True))
        return 0
    jobs = read(stage / "allocations.json")
    require(os.environ["SLURM_JOB_ID"] == jobs[phase], "same verified scheduler allocation")
    if phase == "prior-9-10":
        previous = stage / "prior"
        verify_inputs(previous)
        return record_pair(campaign, previous / "9-10.json", previous / "9-10-comparison.json",
                           previous / "9-10-receipt.json")
    if phase == "gate":
        prepare_windows(stage, campaign, jobs)
        return 0
    if phase.startswith("window-"):
        level = int(phase.removeprefix("window-"))
        prepared_run(stage, jobs, level)
        directory = stage / "windows" / str(level)
        (directory / "submission").mkdir()
        (directory / "submission/job-id.txt").write_text(jobs[phase] + "\n")
        return 0
    require(phase in ("pair-8-9", "pair-9-10"), "registered pair phase")
    levels = tuple(map(int, phase.removeprefix("pair-").split("-")))
    folder = stage / phase
    folder.mkdir()
    plan_path = folder / "plan.json"
    write(plan_path, dict(runs=[prepared_run(stage, jobs, level) for level in levels]))
    return record_pair(stage / "windows", plan_path, folder / "comparison.json", folder / "receipt.json")


if __name__ == "__main__":
    raise SystemExit(main())
