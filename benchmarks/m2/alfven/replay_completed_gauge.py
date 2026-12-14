"""Audit only the closed B01 comparisons beyond the accepted 15-window prefix."""
import argparse
from pathlib import Path

from checkpoint_pair_data import file_pin
from review_checkpoint_gauge import audit_chain
from review_initial import require
from slurm_b01_window import read, write

LAST = {"standing": 31, "travelling": 32}
PREFIX = 15
BASE = "b01-rounded-chart-window10-20261206"
PREVIOUS = "b01-rounded-gauge-incremental-w15-20261207"
CONTROLLER = "b01-rounded-integer-gzip-period-20261206"
BOOSTS = [[2., -1., .5], [10., 7., -3.]]


def checked_window(stage, wave, window):
    """Match the comparison receipt to all three frames and the next parent."""
    case = stage / wave / f"window{window}"
    child = case.parent / f"window{window + 1}" / "parent-window.json"
    control = stage / CONTROLLER / wave / f"gzip-compare-{window:03d}"
    launched = read(control / "dispatch.json")
    receipt = read(control / "comparison.json")
    previous = receipt["previous"]
    parent = read(child)
    prepared = case / "prepared.json"
    submitted = case / "submissions.json"
    jobs = read(submitted)["jobs"]
    labels = {f"{wave}-{i}" for i in range(3)}
    require(launched["job"] == receipt["job"] and receipt["passed"] is True
            and receipt["comparison"] == file_pin(child) and parent["passed"] is True
            and 0 < receipt["end"] == parent["end"]
            and all((d["wave"], d["window"]) == (wave, window)
                    for d in (launched, previous, parent, read(prepared))),
            "comparison identity, checkpoint and wave")
    require(previous["prepared"] == file_pin(prepared)
            and previous["submitted"] == file_pin(submitted)
            and previous["jobs"] == jobs and set(jobs) == set(parent["inputs"]) == labels
            and len(set(jobs.values())) == 3, "three submitted frames")
    require([p["boost"] for p in parent["pairs"]] == BOOSTS
            and all(p["passed"] is True and p["window"] == window and p["wave"] == wave
                    for p in parent["pairs"]), "both registered boost comparisons")
    for label, job in jobs.items():
        frame = case / "cases" / label / "runs" / job
        require(job.isdigit() and parent["inputs"][label]["passed"] is True
                and parent["inputs"][label] == read(frame / "verified.json")
                and (frame / "stdout.raw").is_file(), "native receipt and raw stream")
    return case, jobs, parent, receipt["comparison"]


def replay(root, prefix, wave, boost):
    label = f"{wave}-{boost}"
    earlier = root / PREVIOUS / label
    plan_path = earlier / "plan.json"
    report_path = earlier / "review.json"
    expected = read(prefix)
    saved = expected["records"][label]
    plan = read(plan_path)
    require(expected["passed"] is True and file_pin(report_path) == saved["report"]
            and read(report_path)["plan"] == file_pin(plan_path)
            and read(report_path)["windows"][-1] == saved["added_window"]
            and (plan["wave"], plan["boost"], len(plan["windows"])) == (wave, boost, PREFIX),
            "published 15-window prefix")
    comparisons = []
    for window in range(PREFIX + 1, LAST[wave] + 1):
        case, jobs, parent, digest = checked_window(root / BASE, wave, window)
        plan["windows"].append(dict(path=str(case), job=jobs[label]))
        comparisons.append(dict(window=window, end=parent["end"], comparison=digest))
    result = audit_chain(plan, prefix=(plan_path, report_path, saved["report"]))
    added = result["windows"][PREFIX:]
    require(len(added) == len(comparisons) and result["passed"] is True
            and all(row["end"] == pair["end"] and row["window"] == pair["window"]
                    and row["max_stage_normalized_mean_drift"] <= 1e-9
                    for row, pair in zip(added, comparisons)), "gauge coverage and mean field")
    return dict(result, comparisons=comparisons, full_period=False)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("prefix", type=Path)
    cli.add_argument("wave", choices=LAST)
    cli.add_argument("boost", type=int, choices=range(3))
    cli.add_argument("report", type=Path)
    args = cli.parse_args()
    write(args.report, replay(args.root.resolve(), args.prefix, args.wave, args.boost))
