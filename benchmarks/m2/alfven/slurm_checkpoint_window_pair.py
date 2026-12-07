"""Compare two closed Slurm C02 windows using their reviewed compact face records."""

import argparse
from contextlib import closing
import json
from pathlib import Path

from checkpoint_pair_data import file_pin, records
from compare_metric_event_windows import compare
from review_initial import require


def read(path):
    return json.loads(path.read_bytes())


def reviewed_window(root, run):
    stage = root / run["directory"]
    require(file_pin(stage / "inputs.sha256") == run["manifest"]
            and (stage / "submission/job-id.txt").read_text().strip() == run["job"],
            "same submitted C02 window and inputs")
    case_path = stage / "input/case.json"
    require(file_pin(case_path) == run["case"], "same registered C02 case")
    case = read(case_path)
    output = stage / "output"
    verified = read(output / "verified.json")
    require(verified["workflow"] == f"slurm/{run['job']}" and verified["passed"] is True
            and verified["whole_C02"] is False and (output / "returncode.txt").read_text().strip() == "0",
            "independently reviewed successful C02 window")
    held = {}
    for role, name in (("native", "result.json"), ("review", "review.json"),
                       ("capture", "checkpoint.json"), ("checkpoint", "checkpoint.bin")):
        held[role] = file_pin(output / name)
        require(held[role] == verified[role], "same closed C02 " + role)
    native, review, capture = (read(output / name) for name in ("result.json", "review.json", "checkpoint.json"))
    require(case == native["case"] == review["case"] and case["event_level"] == run["level"]
            and native["workflow"] == review["workflow"] == verified["workflow"]
            and native["returncode"] == 0 and native["timed_out"] is False
            and capture["complete"] is True and review["passed"] is True
            and capture["intervals"] == review["intervals"] == run["intervals"]
            and capture["checkpoint"] == held["checkpoint"]
            and review["raw_sha256"] == native["stdout_sha256"] == capture["stdout_sha256"]
            and review["pair_records"] == verified["pair_records"], "joined original C02 window outputs")
    pair = dict(workflow=review["workflow"], reviewer=review["workflow"], native_sha256=held["native"]["sha256"],
                review_sha256=held["review"]["sha256"], stdout_sha256=native["stdout_sha256"],
                checkpoint_sha256=held["checkpoint"]["sha256"], pair_records=review["pair_records"])
    return output / "pair-records.gz", native, review, pair


def invariant(case):
    args = case["args"]
    require(len(args) == 8 and args[0] == "metric-event-resume"
            and args[5] == str(case["event_level"]), "registered C02 refinement argument")
    return dict(case, event_level=None, args=args[:5] + args[6:])


def compare_windows(root, plan):
    lower, upper = (reviewed_window(root, run) for run in plan["runs"])
    require(lower[3]["workflow"] != upper[3]["workflow"]
            and invariant(lower[1]["case"]) == invariant(upper[1]["case"])
            and lower[2]["clock"] == upper[2]["clock"]
            and lower[2]["parent_sha256"] == upper[2]["parent_sha256"], "adjacent C02 windows share one parent and clock")
    with closing(records(*lower[:3])) as coarse, closing(records(*upper[:3])) as fine:
        report = compare(coarse, fine)
    require(report["levels"] == [run["level"] for run in plan["runs"]]
            and report["intervals"] == [run["intervals"] for run in plan["runs"]]
            and report["last_tick"] == lower[2]["clock"]["ticks"], "exact paired C02 time partitions")
    return dict(inputs=dict(coarse=lower[3], fine=upper[3]), **report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = compare_windows(args.root, read(args.plan))
    with args.output.open("x") as stream:
        json.dump(report, stream, default=str, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    raise SystemExit(0 if report["passed"] else 1)
