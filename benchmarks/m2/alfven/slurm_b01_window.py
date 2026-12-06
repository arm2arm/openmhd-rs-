"""Capture and independently review one resolved-face B01 window on Slurm."""
import argparse
import gzip
import json
import os
from pathlib import Path
import time

from checkpoint_pair_data import file_pin
from checkpoint_window_case import capture, verify_inputs
from evolution_inputs import ROUNDED_CHART
from review_boost import checkpoint_workflow_id
from review_checkpoint_window import SCHEMA, checkpoint_parent, measure
from review_evolution import RawLines
from review_initial import require
from run import capture as run_native, digest


SUPPORT_REVIEW_READERS = (
    "jitter_geometry.py",
    "review_evolution.py",
    "review_metric_event_window.py",
    "review_checkpoint_window.py",
    "slurm_b01_window.py",
)
STRONG_BOOST_REVIEW = "m2c-b01-strong-boost-review-v1"


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("x") as stream:
        json.dump(value, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def review_worker_count(plan, case):
    workers = plan["workers"]
    require(type(workers) is int, "integer B01 review allocation")
    qualified = plan.get("strong_boost_review")
    if qualified is None:
        require(workers in (4, 8), "registered B01 review allocation")
    else:
        readers = plan["readers"]
        require(qualified["schema"] == STRONG_BOOST_REVIEW
                and case["periodic_chart"] == ROUNDED_CHART
                and plan["reuse_vertex_supports"] is True
                and workers == (12 if case["boost"] == 2 else 8)
                and readers["initial_geometry.py"] == qualified["moment_reader"]
                    == plan["integer_moment_reader"]["replacement"]
                and readers["review_checkpoint_window.py"] == qualified["checkpoint_reader"]
                and readers["slurm_b01_window.py"] == qualified["wrapper"],
                "qualified twelve-worker review of the strongest B01 boost only")
    return workers


def closure(plan, case):
    reuse_vertex_supports = plan.get("reuse_vertex_supports", False)
    review_worker_count(plan, case)
    require(plan["schema"] == "m2c-b01-slurm-window-plan-v1"
            and plan["case"] == file_pin(Path("case.json"))
            and plan["catalog"] == file_pin(Path("catalog.txt"))
            and plan["program_gzip"] == file_pin(Path("program.gz"))
            and type(reuse_vertex_supports) is bool
            and (not reuse_vertex_supports or set(SUPPORT_REVIEW_READERS) <= plan["readers"].keys())
            and case["threads"] == 4, "closed B01 allocation inputs")
    for name, pin in plan["readers"].items():
        require(Path(name).name == name and name.endswith(".py")
                and file_pin(Path(name)) == pin, "original reader " + name)
    require(digest(gzip.decompress(Path("program.gz").read_bytes())) == case["binary"],
            "same checkpoint-capable executable")
    verify_inputs(case)
    if plan["parent"] is None:
        require(case["window"] == 1, "original first B01 window")
        return None, None, None
    parent_file, prior_file = Path("parent.bin"), Path("parent-review.json")
    require(case["window"] > 1 and plan["parent"]["checkpoint"] == file_pin(parent_file)
            and plan["parent"]["review"] == file_pin(prior_file), "sealed B01 parent inputs")
    parent, prior = parent_file.read_bytes(), read(prior_file)
    original = None
    if "original_checkpoint" in plan["parent"]:
        original_file = Path("parent-original.bin")
        require(plan["parent"]["original_checkpoint"] == file_pin(original_file), "sealed original B01 parent")
        original = original_file.read_bytes()
    else:
        require(not Path("parent-original.bin").exists() and prior["case"]["source"] == case["source"],
                "same source through B01 restart")
    require(prior["case"]["boost"] == case["boost"], "same frame through B01 restart")
    checkpoint_parent(parent, prior, case, original)
    return parent, prior, original


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    plan_path = Path("review-plan.json")
    plan, case = read(plan_path), read(Path("case.json"))
    parent, prior, original = closure(plan, case)
    if args.preflight:
        print(json.dumps(dict(plan=file_pin(plan_path), source=case["source"], binary=case["binary"],
                              native_executed=False), sort_keys=True))
        return
    workflow = checkpoint_workflow_id("slurm/" + os.environ["SLURM_JOB_ID"])
    require(int(os.environ["SLURM_CPUS_PER_TASK"]) == len(os.sched_getaffinity(0)) == plan["workers"]
            and int(os.environ["SLURM_NTASKS"]) == 1, "one Slurm task with the declared B01 CPUs")
    os.environ["RAYON_NUM_THREADS"] = str(case["threads"])
    native = run_native(case, case["args"], case["seconds"])
    native["workflow"] = workflow
    write(Path("result.json"), native)
    captured = capture(case, native)
    write(Path("checkpoint.json"), captured)
    require(captured["complete"] is True, "complete physical B01 checkpoint")
    checkpoint = Path("checkpoint.bin")
    state = checkpoint.read_bytes()
    require(file_pin(checkpoint) == captured["checkpoint"], "original completed B01 checkpoint")

    start = time.monotonic()
    with Path("stdout.raw").open("rb") as stream:
        data = measure(RawLines(stream), native, Path("catalog.txt").read_bytes(), state, plan["workers"],
                       parent, prior, capture_boost_endpoints=True,
                       reuse_vertex_supports=plan.get("reuse_vertex_supports", False), original_parent=original)
    require((data["intervals"], data["checkpoint"]["sha256"])
            == (captured["intervals"], captured["checkpoint"]["sha256"]),
            "independent B01 replay of the captured endpoint")
    review = dict(schema=SCHEMA, passed=True, whole_C02=False, case=case, workflow=workflow,
                  raw_sha256=native["stdout_sha256"], review_seconds=time.monotonic()-start,
                  input_plan_sha256=file_pin(plan_path)["sha256"], **data)
    if prior is not None:
        review["parent_review_sha256"] = plan["parent"]["review"]["sha256"]
    write(Path("review.json"), review)
    write(Path("verified.json"), dict(workflow=workflow, plan=file_pin(plan_path),
          native=file_pin(Path("result.json")), capture=file_pin(Path("checkpoint.json")),
          review=file_pin(Path("review.json")), checkpoint=file_pin(checkpoint), passed=True,
          whole_B01=False, whole_C02=False))


if __name__ == "__main__":
    main()
