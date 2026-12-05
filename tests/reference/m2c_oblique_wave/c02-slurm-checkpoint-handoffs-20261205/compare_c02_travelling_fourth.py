"""Verify the sealed travelling allocations and independently reduce an adjacent pair."""

import argparse
import os
from pathlib import Path

from advance_slurm_checkpoint_window import read, require, verify_inputs, write
from checkpoint_pair_data import file_pin
from slurm_checkpoint_window_pair import compare_windows
from stage_slurm_travelling_fourth import COUNTS, LEVELS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("phase", choices=("native", "pair"))
    parser.add_argument("selection")
    args = parser.parse_args()
    stage = args.stage
    allocation = read(stage / "allocations.json")
    work = stage / "windows"
    prepared_path = work / "prepared.json"
    prepared = read(prepared_path)
    require(prepared["parent"]["wave"] == "travelling" and prepared["parent"]["next_window"] == 4
            and [r["job"] for r in prepared["parent"]["pairs"]] == ["198", "491"],
            "registered finest travelling parent")
    job = os.environ["SLURM_JOB_ID"]
    if args.phase == "native":
        level = args.selection
        require(job == allocation["window-" + level], "released travelling allocation")
        levels = (int(level),)
    else:
        require(args.selection in ("8-9", "9-10")
                and job == allocation["pair-" + args.selection], "released exact travelling comparison")
        levels = tuple(map(int, args.selection.split("-")))
    runs = []
    for level in levels:
        directory = work / str(level)
        manifest = file_pin(directory / "inputs.sha256")
        require(manifest == prepared["plans"][str(level)], "exact prepared window manifest")
        verify_inputs(directory)
        case = read(directory / "input/case.json")
        require((case["wave"], case["mesh"], case["motion"], case["n"], case["window"], case["event_level"])
                == ("travelling", "regular", "deforming", 8, 4, level)
                and case["parent_sha256"] == prepared["parent"]["checkpoint"]["sha256"],
                "travelling window retains the selected physical case")
        runs.append(dict(level=level, intervals=COUNTS[LEVELS.index(level)], directory=str(level),
                         job=allocation["window-" + str(level)], manifest=manifest,
                         case=file_pin(directory / "input/case.json")))
    if args.phase == "native":
        return 0
    output = stage / ("comparison-" + args.selection)
    output.mkdir()
    report = compare_windows(work, dict(runs=runs))
    # The pair API returns exact rational quantities. Use the same string encoding as its CLI.
    import json
    path = output / "comparison.json"
    with path.open("x") as stream:
        json.dump(report, stream, default=str, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    write(output / "receipt.json", dict(job=job, plans=file_pin(prepared_path), runs=runs,
                                        report=file_pin(path), passed=report["passed"]))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
