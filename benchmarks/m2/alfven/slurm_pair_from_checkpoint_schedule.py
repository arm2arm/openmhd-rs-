"""Compare adjacent checkpoints using their independently reviewed event schedules."""

import argparse
import json
import os
from pathlib import Path
import subprocess

from advance_slurm_checkpoint_window import read, verify_inputs, write
from checkpoint_pair_data import file_pin
from review_initial import require
from slurm_checkpoint_window_pair import compare_windows, invariant


def scheduled_run(root, run):
    """Bind the plan to the actual covered interval count of the selected level."""
    directory = root / run["directory"]
    output = directory / "output"
    verified = read(output / "verified.json")
    review_path = output / "review.json"
    require(verified["workflow"] == f"slurm/{run['job']}" and verified["passed"] is True
            and verified["whole_C02"] is False and file_pin(review_path) == verified["review"],
            "same independently reviewed native allocation")
    review = read(review_path)
    level = run["level"]
    clock = review["clock"]
    count = review["intervals"]
    require(review["clock"]["end"] == review["checkpoint"]["time"]
            and type(count) is int and count == clock["counts"][str(level)]
            and (1 << level) <= count <= clock["ticks"],
            "complete original independently reviewed event schedule")
    return dict(run, intervals=count)


def select(campaign, source, levels):
    directory = campaign / source["directory"]
    manifest = directory / "stage.sha256"
    require(file_pin(manifest) == source["manifest"], "the original released checkpoint ladder")
    subprocess.run(["sha256sum", "--quiet", "--strict", "-c", manifest.name], cwd=directory, check=True)
    allocations = read(directory / "allocations.json")
    work = directory / "windows"
    prepared_path = work / "prepared.json"
    prepared = read(prepared_path)
    parent = prepared["parent"]
    require(parent["wave"] == source["wave"] and parent["next_window"] == source["window"]
            and [row["job"] for row in parent["pairs"]] == source["parent_pairs"],
            "same certified preceding continuation")
    expected = invariant(parent["previous_case"])
    expected.update(window=source["window"], parent_sha256=parent["checkpoint"]["sha256"])
    runs = []
    for level in levels:
        job = source["windows"][str(level)]
        require(job == allocations["window-" + str(level)], "the originally released native allocation")
        window = work / str(level)
        digest = file_pin(window / "inputs.sha256")
        require(digest == prepared["plans"][str(level)], "same sealed window inputs")
        verify_inputs(window)
        case_path = window / "input/case.json"
        case = read(case_path)
        require(case["event_level"] == level and invariant(case) == expected
                and read(window / "input/verified-parent.json") == parent,
                "same case, parent checkpoint and represented wave")
        runs.append(scheduled_run(work, dict(directory=str(level), job=job, level=level,
                                            case=file_pin(case_path), manifest=digest)))
    return work, runs, file_pin(prepared_path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("wave", choices=("standing", "travelling"))
    parser.add_argument("pair", choices=("8-9", "9-10"))
    args = parser.parse_args()
    stage, campaign, wave, pair = args.stage, args.campaign, args.wave, args.pair
    phase = f"{wave}-{pair}"
    job = os.environ["SLURM_JOB_ID"]
    require(read(stage / "allocations.json")[phase] == job, "the released comparison allocation")
    source = read(stage / "sources.json")[wave]
    levels = tuple(map(int, pair.split("-")))
    work, runs, prepared = select(campaign, source, levels)
    result = stage / phase
    result.mkdir()
    plan_path = result / "plan.json"
    write(plan_path, dict(runs=runs))
    report = compare_windows(work, read(plan_path))
    path = result / "comparison.json"
    with path.open("x") as stream:
        json.dump(report, stream, default=str, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    write(result / "receipt.json", dict(job=job, source_manifest=source["manifest"], prepared=prepared,
                                       plan=file_pin(plan_path), report=file_pin(path), passed=report["passed"]))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
