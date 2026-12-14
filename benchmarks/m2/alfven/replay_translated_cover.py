"""Time the exact translated cover against one released window-36 native stream."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
import time

from translated_cover import LEGACY, MODULE, NATIVE, WAVES, file_pin, pin, qualified_reader, require, sha


def read(path):
    return json.loads(path.read_bytes())


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def replay(root, proof, wave, boost, output):
    label = f"{wave}-{boost}"
    window = root / wave / "window36"
    case = window / "cases" / label
    job = read(window / "submissions.json")["jobs"][label]
    require(job == str((2383 if wave == "standing" else 2387) + boost), "window 36 job")
    inputs = case / "inputs"
    original = case / "runs" / job
    plan = read(inputs / "review-plan.json")
    native = read(original / "result.json")
    retained = read(original / "review.json")
    verified = read(original / "verified.json")
    workers = 12 if boost == 2 else 8
    require(workers == plan["workers"] == len(os.sched_getaffinity(0))
            and plan["reuse_vertex_supports"] is True, "same CPU allocation and support reuse")
    for key, path in (("native", original / "result.json"), ("review", original / "review.json"),
                      ("checkpoint", original / "checkpoint.bin"), ("plan", inputs / "review-plan.json")):
        require(file_pin(path) == verified[key], "changed original " + key)
    require(verified["passed"] is retained["passed"] is True
            and verified["workflow"] == retained["workflow"] == native["workflow"] == "slurm/" + job
            and retained["raw_sha256"] == native["stdout_sha256"]
            and retained["case"] == native["case"] == read(inputs / "case.json")
            and native["case"]["binary"] == NATIVE and native["case"]["window"] == 36
            and native["case"]["wave"] == wave and native["case"]["boost"] == boost,
            "original reviewed trajectory")
    require(plan["readers"][MODULE]["sha256"] == LEGACY
            and all(Path(name).name == name and file_pin(inputs / name) == expected
                    for name, expected in plan["readers"].items())
            and file_pin(inputs / "catalog.txt") == plan["catalog"]
            and file_pin(inputs / "parent.bin") == plan["parent"]["checkpoint"]
            and file_pin(inputs / "parent-review.json") == plan["parent"]["review"],
            "only the qualified cover may differ")
    trace = original / "stdout.raw"
    require(file_pin(trace) == dict(bytes=native["native_stdout_bytes"], sha256=native["stdout_sha256"]),
            "native trace digest")

    candidate = qualified_reader(proof)
    output.mkdir()
    reader = output / MODULE
    reader.write_bytes(candidate)
    sys.path.insert(0, str(inputs.resolve()))
    spec = importlib.util.spec_from_file_location(MODULE[:-3], reader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    import review_checkpoint_window as checkpoint
    from review_evolution import RawLines

    require(Path(checkpoint.__file__).resolve() == (inputs / "review_checkpoint_window.py").resolve()
            and checkpoint.measure_snapshot is module.measure_snapshot, "review reader selection")
    start = time.monotonic()
    with trace.open("rb") as stream:
        computed = checkpoint.measure(
            RawLines(stream), native, (inputs / "catalog.txt").read_bytes(),
            (original / "checkpoint.bin").read_bytes(), workers,
            (inputs / "parent.bin").read_bytes(), read(inputs / "parent-review.json"),
            capture_boost_endpoints=True, reuse_vertex_supports=True)
    elapsed = time.monotonic() - start
    receipts = {"schema", "passed", "whole_C02", "case", "workflow", "raw_sha256",
                "review_seconds", "input_plan_sha256", "parent_review_sha256"}
    old = encode({key: value for key, value in retained.items() if key not in receipts})
    new = encode(computed)
    (output / "science.json").write_bytes(new)
    require(old == new and len(computed["ledgers"]) == computed["intervals"] == (256 if boost == 1 else 257),
            "complete identical independent science")
    record = dict(label=label, archived_job=job, review_job=os.environ["SLURM_JOB_ID"],
                  original=verified, native=retained["raw_sha256"], science=pin(new),
                  intervals=computed["intervals"], candidate=pin(candidate),
                  previous=plan["readers"][MODULE], workers=workers, native_executed=False,
                  original_seconds=retained["review_seconds"], replay_seconds=elapsed)
    (output / "result.json").write_bytes(encode(record))
    print(label, record["intervals"], record["original_seconds"], elapsed, sha(new))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("proof", type=Path)
    cli.add_argument("wave", choices=WAVES)
    cli.add_argument("boost", type=int, choices=range(3))
    cli.add_argument("output", type=Path)
    replay(**vars(cli.parse_args()))
