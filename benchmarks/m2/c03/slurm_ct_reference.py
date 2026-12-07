"""Run one Cartesian C03 reference case with separate cycle-zero and endpoint reviews."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from reference import pin, record
from review_ct_workspace import review, review_cycle_zero
from review_initial import require


def run(inputs, job_id):
    case = json.loads((inputs / "case.json").read_bytes())
    driver = inputs / "reference.py"
    initial = Path("cycle-zero")
    initial.mkdir()
    subprocess.run([sys.executable, "-B", driver, "initial", inputs], cwd=initial, check=True)
    zero_review = review_cycle_zero(initial, inputs)
    record(initial / "review.json", zero_review)
    expected = inputs / "expected-cycle-zero.json"
    if expected.exists():
        require(zero_review["table"] == json.loads(expected.read_bytes()),
                "reproduced the registered original cycle-zero table")

    derived = Path("review-inputs")
    derived.mkdir()
    for name in ("case.json", "athinput.initial", "review-plan.json"):
        shutil.copyfile(inputs / name, derived / name)
    shutil.copyfile(initial / "review.json", derived / "cycle-zero-review.json")
    origin = dict(selection=case, workflow=f"slurm/{job_id}/cycle-zero", table=zero_review["table"],
                  cycle_zero_review=pin((derived / "cycle-zero-review.json").read_bytes()))
    record(derived / "cycle-zero-origin.json", origin)

    evolution = Path("evolution")
    evolution.mkdir()
    subprocess.run([sys.executable, "-B", driver, "evolve", inputs], cwd=evolution, check=True)
    result = review(evolution, derived, slurm_job_id=job_id)
    record(evolution / "review.json", result)
    require(result["passed"] is True, "independent Cartesian reference checks")
    record(Path("verified.json"), dict(workflow=f"slurm/{job_id}", selection=case,
                                      review=pin((evolution / "review.json").read_bytes()),
                                      cycle_zero=origin["cycle_zero_review"], physical_C03=False, passed=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    args = parser.parse_args()
    job = os.environ.get("SLURM_JOB_ID", "")
    require(job.isdecimal() and len(os.sched_getaffinity(0)) == int(os.environ["SLURM_CPUS_PER_TASK"]) == 1,
            "the declared one-CPU Slurm reference allocation")
    run(args.inputs.resolve(strict=True), job)
