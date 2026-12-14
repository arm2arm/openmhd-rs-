"""Complete the standing-wave comparison after the independent review of run 1483."""
import argparse
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from advance_b01_slurm import closed_case
from evolution_inputs import RESOLVED_RESUME_PARENTS
from oblique_wave import END
from replay_completed_gauge import BASE, BOOSTS, PREVIOUS, checked_window
from review_b01_period import review_frame
from review_boost import deforming_pair
from review_checkpoint_gauge import audit_chain
from review_initial import require
from slurm_b01_window import file_pin, read, write


def compare(stage, recovered):
    folder = stage / "standing/window32"
    prepared = folder / "prepared.json"
    submitted = read(folder / "submissions.json")
    jobs = {f"standing-{i}": str(1481+i) for i in range(3)}
    require(submitted["plan"] == file_pin(prepared) and submitted["jobs"] == jobs,
            "original interrupted window and three jobs")
    records, directories = [], {}
    for i, (name, job) in enumerate(jobs.items()):
        original = folder / "cases" / name
        case = recovered if i == 2 else original
        require(file_pin(case / "inputs.sha256") == read(prepared)["cases"][name],
                "submitted input hashes")
        _, output, report, verified, parent = closed_case(case, job)
        if i == 2:
            receipt = read(output / "recovery.json")
            require(receipt["native_job"] == job and receipt["review_job"] != job
                    and receipt["native_rerun"] is False and receipt["inputs"] == verified
                    and receipt["verified"] == file_pin(output / "verified.json")
                    and receipt["reader"] == file_pin(case / "inputs/review_checkpoint_window.py"),
                    "separate recovery provenance")
            for item in ("job.id", "result.json", "checkpoint.json", "checkpoint.bin"):
                require(file_pin(original / "runs" / job / item) == file_pin(output / item),
                        "unaltered original capture")
        first = RESOLVED_RESUME_PARENTS[report["case"]["args"][0]]
        review_frame(report, verified["review"], "standing", i, 32, parent, first)
        records.append(report)
        directories[name] = case
    pairs = [deforming_pair(records[0], row) for row in records[1:]]
    require([p["boost"] for p in pairs] == BOOSTS and all(p["passed"] is True for p in pairs)
            and all(abs(r["final"]["time"] - END/4) <= 8*math.ulp(END/4) for r in records),
            "both standing boost comparisons at a quarter period")
    return pairs, directories, receipt


def extend(root, recovered, previous, pins, boost):
    stage = root / BASE
    label = f"standing-{boost}"
    pairs, cases, recovery = compare(stage, recovered)
    prefix_path = previous / (label + ".json")
    require(file_pin(prefix_path) == read(pins)[label], "original 31-window audit")
    prefix = read(prefix_path)
    plan = read(root / PREVIOUS / label / "plan.json")
    require(prefix["passed"] is True and len(prefix["windows"]) == 31
            and prefix["reviewed_prefix"]["report"] == file_pin(root / PREVIOUS / label / "review.json")
            and len(prefix["comparisons"]) == 16, "accepted standing chain")
    for i in range(16, 32):
        case, jobs, parent, digest = checked_window(stage, "standing", i)
        require(prefix["comparisons"][i-16] == dict(window=i, end=parent["end"], comparison=digest),
                "same closed comparisons")
        plan["windows"].append(dict(path=str(case), job=jobs[label]))
    # The published compact reports omit the absolute plan. Rebuild that
    # index locally. audit_chain verifies the accepted ledger at every step.
    with TemporaryDirectory() as work:
        index = Path(work) / "index.json"
        report = Path(work) / "prefix.json"
        write(index, plan)
        write(report, dict(prefix, plan=file_pin(index)))
        plan["windows"].append(dict(case_directory=str(cases[label]), job=str(1481+boost)))
        result = audit_chain(plan, prefix=(index, report, file_pin(report)))
    last = result["windows"][-1]
    require(last["window"] == 32 and last["max_stage_normalized_mean_drift"] <= 1e-9,
            "window 32 mean field")
    return dict(standing=label, prefix=file_pin(prefix_path), window=last, comparisons=pairs,
                recovery=recovery, passed=True, full_period=False)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("recovered_case", type=Path)
    cli.add_argument("previous", type=Path)
    cli.add_argument("pins", type=Path)
    cli.add_argument("boost", type=int, choices=range(3))
    cli.add_argument("report", type=Path)
    args = cli.parse_args()
    write(args.report, extend(args.root.resolve(), args.recovered_case.resolve(),
                              args.previous, args.pins, args.boost))
