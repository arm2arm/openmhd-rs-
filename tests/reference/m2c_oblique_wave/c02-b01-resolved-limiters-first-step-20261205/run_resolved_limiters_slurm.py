"""Verify and compare the selected resolved-limiters Heun interval on Slurm."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from collections import Counter

from review_evolution import RawLines
from review_split_boost_step import compare_steps, measure


def pin(data):
    return hashlib.sha256(data).hexdigest()


def emit(path, value):
    with path.open("x") as out:
        json.dump(value, out, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")


def execute(stage, selector, job):
    inputs = json.loads((stage/"selection.json").read_bytes())
    catalog = (stage/"catalog.txt").read_bytes()
    binary = stage/"m2c-alfven"
    if pin(binary.read_bytes()) != inputs["binary"] or pin(catalog) != inputs["catalog_sha256"]:
        raise ValueError("the existing built binary and original registered catalog must match")
    root = stage/"runs"/job
    root.mkdir()
    (root/"catalog.txt").write_bytes(catalog)
    args = ["metric-event-split-resolved-limiters-step", "standing", "catalog.txt", "4", "128", "8", selector]
    case = dict(args=args, wave="standing", boost=int(selector), n=8, mesh="regular",
                motion="deforming", threads=4, cap_count=128, event_level=8, **inputs)
    receipt = dict(workflow=f"slurm/{job}", case=case, timed_out=False)
    raw_path, log_path = root/"stdout.raw", root/"stderr"
    start = time.monotonic()
    with raw_path.open("xb") as out, log_path.open("xb") as err:
        try:
            p = subprocess.run([binary, *args], cwd=root, stdout=out, stderr=err, timeout=1080)
            receipt["returncode"] = p.returncode
        except subprocess.TimeoutExpired:
            receipt.update(returncode=None, timed_out=True)
    raw = raw_path.read_bytes()
    receipt.update(stdout_sha256=pin(raw), native_stdout_bytes=len(raw), stderr_sha256=pin(log_path.read_bytes()),
                   elapsed_seconds=time.monotonic()-start,
                   counts=dict(Counter(line.partition(b" ")[0].strip().decode("ascii") for line in raw.splitlines())))
    emit(root/"native.json", receipt)
    if receipt["returncode"] != 0:
        raise SystemExit("the selected Heun interval did not complete")
    with raw_path.open("rb") as stream:
        result = measure(RawLines(stream), receipt, catalog, 4)
    result["workflow"] = receipt["workflow"]
    emit(root/"review.json", result)


def compare(stage, parents, job):
    root = stage/"runs"/job
    root.mkdir()
    originals = [json.loads((stage/"runs"/origin/"review.json").read_bytes()) for origin in parents]
    if len(originals) != 3 or any(r["workflow"] != f"slurm/{origin}" for r, origin in zip(originals, parents)):
        raise ValueError("reports from the three actual allocations are required")
    results = [compare_steps(originals[0], row) for row in originals[1:]]
    for boost, result in enumerate(results, 1):
        emit(root/f"pair-{boost}.json", result)
    passed = all(row["passed"] for row in results)
    emit(root/"summary.json", dict(schema="m2c-b01-resolved-limiters-first-step-v1",
                                   workflow=f"slurm/{job}", passed=passed, parents=parents,
                                   results=results, full_evolution_passed=False))
    return 0 if passed else 1


if __name__ == "__main__":
    stage, selection, *parents = sys.argv[1:]
    job = os.environ["SLURM_JOB_ID"]
    cpus = 1 if selection == "pair" else 4
    if (not job.isdecimal() or len(os.sched_getaffinity(0)) != cpus
            or int(os.environ["SLURM_CPUS_PER_TASK"]) != cpus):
        raise SystemExit("unexpected Slurm allocation")
    if selection == "pair":
        raise SystemExit(compare(Path(stage), parents, job))
    if selection not in {"0", "1", "2"} or parents:
        raise SystemExit("expected one of the registered standing-wave frames")
    execute(Path(stage), selection, job)
