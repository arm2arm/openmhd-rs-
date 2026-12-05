"""Verify the mixed REANA/Slurm C02 parent and stage its fourth travelling window."""

import argparse
from pathlib import Path
import shutil
import subprocess

from advance_slurm_checkpoint_window import prepare, read, require, verify_pair_report, write
from checkpoint_pair_data import file_pin
from compare_metric_event_windows import original
from review_checkpoint_window import previous_state, read_checkpoint
from slurm_checkpoint_window_pair import invariant


LEVELS = (8, 9, 10)
COUNTS = (258, 514, 1026)


def verify_pair(folder, levels, inputs, ticks):
    report_path = folder / "output/comparison.json"
    report = read(report_path)
    counts = [COUNTS[LEVELS.index(level)] for level in levels]
    verify_pair_report(report, list(levels), counts, ticks, inputs)
    require(read(folder / "input/pair.json") == inputs, "same original comparison input witnesses")
    receipt_path = folder / "output/receipt.json"
    receipt = read(receipt_path)
    require(receipt["passed"] is True, "passing original travelling comparison receipt")
    return dict(levels=list(levels), job=receipt["job_id"], inputs=inputs,
                comparison=file_pin(report_path), receipt=file_pin(receipt_path))


def approved_replay(stage, previous):
    replay = previous / "c02-travelling-third-fine-recovery02-newton"
    release = read(stage / "release.json")
    template = stage / "template"
    native_path = replay / "input/native.json"
    review_path = replay / "output/review.json"
    receipt_path = replay / "output/receipt.json"
    require(file_pin(replay / "output.sha256") == release["replay_manifest"]
            and file_pin(native_path) == release["native"]
            and file_pin(receipt_path) == release["replay_receipt"]
            and (replay / "submission/job-id.txt").read_text().strip() == release["review_job"],
            "original finest replay and native launch")
    subprocess.run(["sha256sum", "--strict", "-c", "output.sha256"], cwd=replay, check=True)
    native, review, receipt = map(read, (native_path, review_path, receipt_path))
    origin = stage / "origin"
    case = read(template / "input/case.json")
    source, service, terminal, capture = (
        read(origin / filename) for filename in ("release.json", "service.json", "terminal.json", "capture.json")
    )
    checkpoint = template / "output/checkpoint.bin"
    pinned_checkpoint = file_pin(checkpoint)
    require(source["case"] == case == native["case"] == review["case"]
            and (case["wave"], case["mesh"], case["motion"], case["n"], case["window"], case["event_level"],
                 case["threads"], case["cap_count"], case["memory"], case["seconds"])
            == ("travelling", "regular", "deforming", 8, 3, 10, 4, 128, "16Gi", 14220)
            and terminal["status"] == "finished"
            and terminal["id"] == service["uuid"] == receipt["native_workflow"] == review["workflow"]
            and service["outputs"]["result.json"] == file_pin(native_path)
            and service["outputs"]["checkpoint.json"] == file_pin(origin / "capture.json")
            and receipt["review"] == file_pin(review_path)
            and receipt["job_id"] == release["review_job"]
            and native["returncode"] == 0 and native["timed_out"] is False
            and receipt["passed"] is True and review["passed"] is True and review["whole_C02"] is False
            and receipt["intervals"] == review["intervals"] == capture["intervals"] == COUNTS[-1]
            and capture["complete"] is True and capture["checkpoint"] == pinned_checkpoint
            and capture["parent_sha256"] == review["parent_sha256"] == case["parent_sha256"]
            and native["stdout_sha256"] == review["raw_sha256"] == capture["stdout_sha256"]
            and receipt["pair_records"] == review["pair_records"]
            and review["checkpoint"]["time"] == review["clock"]["end"]
            and review["clock"] == release["clock"],
            "original registered travelling finest checkpoint and independent replay")
    previous_state(read_checkpoint(checkpoint.read_bytes(), case), review, dict(case, window=4))
    fine = dict(workflow=review["workflow"], reviewer=f"slurm/{receipt['job_id']}",
                native_sha256=release["native"]["sha256"], review_sha256=receipt["review"]["sha256"],
                stdout_sha256=review["raw_sha256"], checkpoint_sha256=pinned_checkpoint["sha256"],
                pair_records=review["pair_records"])
    return case, review, fine, pinned_checkpoint, review_path


def select_parent(stage, previous, replay):
    case, review, fine, checkpoint, review_path = replay
    clock = review["clock"]
    published = read(stage / "origin/frozen-lower-decision.json")
    lower = previous / "c02-travelling-third-coarse-newton/pairs/0"
    low = verify_pair(lower, LEVELS[:2], published["actual_inputs"], clock["ticks"])
    require(low["comparison"] == published["report"]
            and read(lower / "output/receipt.json") == published["scheduler"]
            and low["job"] == published["scheduler"]["job_id"] == "198",
            "published and retained lower travelling comparison")
    upper = previous / "c02-travelling-third-fine-pair-recovery02-newton"
    require((upper / "output/comparison.json").is_file(), "the finest travelling comparison has not passed")
    plan = read(stage / "release.json")
    high = verify_pair(upper, LEVELS[1:], dict(coarse=low["inputs"]["fine"], fine=fine), clock["ticks"])
    receipt = read(upper / "output/receipt.json")
    require(high["job"] == plan["comparison_job"]
            == (upper / "submission/job-id.txt").read_text().strip()
            and (upper / "submission/returncode.txt").read_text().strip() == "0"
            and receipt["comparison"] == high["comparison"]
            and receipt["inputs"] == file_pin(upper / "input/pair.json")
            and receipt["fine_review"] == plan["replay_receipt"]
            and file_pin(upper / "inputs.sha256") == plan["comparison_manifest"],
            "same original finest travelling pair, inputs and scheduler receipt")
    for role, level in zip(("coarse", "fine"), LEVELS[:2]):
        _, native, prior_review = original(lower / "input", role, low["inputs"][role])
        require(invariant(native["case"]) == invariant(case) and native["case"]["event_level"] == level
                and prior_review["clock"] == clock, "shared third-window start, clock and physical inputs")
    parent = dict(schema="openmhd-c02-newton-continuation-parent-v1", wave="travelling",
                  window=3, next_window=4, native_workflow=review["workflow"],
                  previous_case=case, endpoint=clock["end"], checkpoint=checkpoint,
                  pairs=[low, high], whole_C02=False)
    return parent, review_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    stage = args.stage
    release = read(stage / "release.json")
    work = stage / "windows"
    require(not work.exists(), "fresh travelling window destinations")
    replay = approved_replay(stage, args.previous)
    if args.preflight:
        try:
            select_parent(stage, args.previous, replay)
        except ValueError as exc:
            require(str(exc) == "the finest travelling comparison has not passed",
                    f"travelling preflight found a prerequisite inconsistency: {exc}")
            ready = False
        else:
            ready = True
        require(not work.exists(), "preflight has no travelling window output")
        print(f"Travelling parent replay verified. Both comparisons available: {ready}.")
        return
    parent, review_path = select_parent(stage, args.previous, replay)
    template = stage / "template"
    shutil.copyfile(review_path, template / "output/review.json")
    work.mkdir()
    for level in LEVELS:
        destination = work / str(level)
        prepare(destination, template, parent["previous_case"], parent, release, stage / "readers",
                level=level, review_workers=8)
    write(work / "prepared.json", dict(parent=parent,
                                      plans={str(l): file_pin(work / str(l) / "inputs.sha256") for l in LEVELS}))


if __name__ == "__main__":
    main()
