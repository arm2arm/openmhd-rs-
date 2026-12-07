"""Prepare the next C02 window from two completed Slurm refinement comparisons."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess

from checkpoint_pair_data import file_pin
from compare_metric_event_windows import LIMIT
from oblique_wave import END
from review_checkpoint_window import previous_state, read_checkpoint
from review_initial import require
from slurm_checkpoint_window_pair import invariant, reviewed_window


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


def verify_inputs(stage):
    subprocess.run(["sha256sum", "--quiet", "--strict", "-c", "inputs.sha256"], cwd=stage, check=True)


def verify_pair_report(report, levels, counts, ticks, inputs):
    require(report["schema"] == "m2c-oblique-wave-refinement-pair-v1"
            and report["levels"] == levels and report["intervals"] == counts
            and report["last_tick"] == ticks and report["inputs"] == inputs
            and report["threshold"] == str(LIMIT) and report["passed"] is True
            and report["final_state"]["within_pair_tolerance"] is True
            and report["exchanges"]["within_pair_tolerance"] is True,
            "a passing adjacent comparison on the exact closed windows")


def select(root, comparisons, plan, new_readers):
    require(file_pin(comparisons / "inputs.sha256") == plan["comparison_manifest"],
            "the released convergence comparison inputs")
    verify_inputs(comparisons)
    pairs = [read(comparisons / f"{label}.json")["runs"] for label in ("8-9", "9-10")]
    require(all(len(pair) == 2 for pair in pairs)
            and pairs[0][1] == pairs[1][0], "the two comparisons share the same middle window")
    runs = [*pairs[0], pairs[1][1]]
    require([run["level"] for run in runs] == [8, 9, 10]
            and [run["job"] for run in runs] == plan["window_jobs"], "the original three window allocations")
    for run in runs:
        require(Path(run["directory"]).name == run["directory"], "a window directory in the campaign root")
        stage = root / run["directory"]
        require(file_pin(stage / "inputs.sha256") == run["manifest"]
                and file_pin(stage / "input/case.json") == run["case"], "the original sealed case")
        verify_inputs(stage)

    finest = root / runs[-1]["directory"]
    case = read(finest / "input/case.json")
    require((case["wave"], case["window"], case["n"], case["mesh"], case["motion"], case["event_level"])
            == (plan["wave"], plan["window"], 8, "regular", "deforming", 10), "the registered finest C02 case")
    require(all(invariant(read(root / run["directory"] / "input/case.json")) == invariant(case)
                for run in runs), "all refinements start from the same registered case and parent")
    readers = read(finest / "input/review-plan.json")["readers"]
    require(set(plan["readers"]) == {"fourier_cell.py", "initial_geometry.py"},
            "only the independently replayed Fourier and geometry modules change")
    for name, pins in plan["readers"].items():
        require(file_pin(finest / "input" / name) == readers[name] == pins["previous"]
                and file_pin(new_readers / name) == pins["replacement"], "the approved review module " + name)
    return runs, finest, case


def closed_parent(root, comparisons, plan, runs, finest, case):
    reviewed = [reviewed_window(root, run) for run in runs]
    prior = reviewed[-1][2]
    endpoint = prior["clock"]["end"]
    require(endpoint == prior["final"]["time"] == prior["checkpoint"]["time"] and endpoint < END
            and all(item[2]["clock"] == prior["clock"] for item in reviewed),
            "a complete common window before the end of the registered period")
    pairs = []
    for index, label in enumerate(("8-9", "9-10")):
        path = comparisons / f"{label}-comparison.json"
        require(path.is_file(), "both adjacent C02 refinement reports must be available")
        report = read(path)
        inputs = dict(coarse=reviewed[index][3], fine=reviewed[index + 1][3])
        levels = [runs[index]["level"], runs[index + 1]["level"]]
        counts = [runs[index]["intervals"], runs[index + 1]["intervals"]]
        verify_pair_report(report, levels, counts, prior["clock"]["ticks"], inputs)
        pairs.append(dict(levels=levels, job=plan["comparison_jobs"][index], inputs=inputs, comparison=file_pin(path)))

    checkpoint = finest / "output/checkpoint.bin"
    next_case = dict(case, window=case["window"] + 1)
    previous_state(read_checkpoint(checkpoint.read_bytes(), case), prior, next_case)
    return dict(schema="openmhd-c02-newton-continuation-parent-v1", wave=case["wave"],
                window=case["window"], next_window=next_case["window"], native_workflow=reviewed[-1][3]["workflow"],
                previous_case=case, endpoint=endpoint, checkpoint=file_pin(checkpoint), pairs=pairs, whole_C02=False)


def prepare(destination, finest, case, parent, plan, new_readers, *, level=8, review_workers=None):
    require(type(level) is int and level in (8, 9, 10), "registered C02 refinement level")
    destination.mkdir()
    inputs = destination / "input"
    shutil.copytree(finest / "input", inputs)
    worker = "slurm_checkpoint_window.sbatch"
    shutil.copyfile(finest / worker, destination / worker)
    review = read(inputs / "review-plan.json")
    next_case = dict(case, window=parent["next_window"], event_level=level,
                     parent_sha256=parent["checkpoint"]["sha256"])
    next_case["args"] = [*case["args"][:5], str(level), *case["args"][6:]]
    (inputs / "case.json").unlink()
    write(inputs / "case.json", next_case)
    for old, new in (("checkpoint.bin", "parent.bin"), ("review.json", "parent-review.json")):
        shutil.copyfile(finest / "output" / old, inputs / new)
    for name, pins in plan["readers"].items():
        shutil.copyfile(new_readers / name, inputs / name)
        require(file_pin(inputs / name) == pins["replacement"], "the staged updated reader " + name)
        review["readers"][name] = pins["replacement"]
    if review_workers is not None:
        require(review_workers in (4, 8) and case["threads"] <= review_workers, "registered C02 review workers")
        for name in ("jitter_reference.py", "review_checkpoint_window.py",
                     "slurm_checkpoint_window.py", "slurm_wave_runtime.py"):
            shutil.copyfile(new_readers / name, inputs / name)
            review["readers"][name] = file_pin(inputs / name)
        review["workers"] = review_workers

    (inputs / "verified-parent.json").unlink(missing_ok=True)
    write(inputs / "verified-parent.json", parent)
    review["case"] = file_pin(inputs / "case.json")
    review["parent"] = dict(checkpoint=parent["checkpoint"], review=file_pin(inputs / "parent-review.json"))
    require(file_pin(inputs / "parent.bin") == parent["checkpoint"]
            and review["parent"]["review"]["sha256"] == parent["pairs"][-1]["inputs"]["fine"]["review_sha256"],
            "the exact finest checkpoint and review were copied")
    review["reader_upgrade"] = dict(source=plan["reader_release"], evidence=plan["reader_evidence"], files=plan["readers"])
    (inputs / "review-plan.json").unlink()
    write(inputs / "review-plan.json", review)
    members = sorted(path for path in destination.rglob("*") if path.is_file())
    with (destination / "inputs.sha256").open("x") as stream:
        for path in members:
            stream.write(f"{file_pin(path)['sha256']}  {path.relative_to(destination)}\n")
    verify_inputs(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("comparisons", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--review-workers", type=int, choices=(4, 8))
    args = parser.parse_args()
    plan = read(args.plan)
    new_readers = args.plan.resolve().parent / "readers"
    require(not args.destination.exists(), "a fresh continuation destination")
    runs, finest, case = select(args.root, args.comparisons, plan, new_readers)
    if args.preflight:
        reviewed = reviewed_window(args.root, runs[0])
        print(json.dumps(dict(window=case["window"], next_window=case["window"] + 1,
                              wave=case["wave"], closed_coarse=reviewed[3]["workflow"],
                              original_window_jobs=plan["window_jobs"],
                              required_comparisons=plan["comparison_jobs"], prepared=False), sort_keys=True))
    else:
        for label in ("8-9", "9-10"):
            require((args.comparisons / f"{label}-comparison.json").is_file(),
                    "both adjacent C02 refinement reports must be available")
        parent = closed_parent(args.root, args.comparisons, plan, runs, finest, case)
        prepare(args.destination, finest, case, parent, plan, new_readers, review_workers=args.review_workers)


if __name__ == "__main__":
    main()
