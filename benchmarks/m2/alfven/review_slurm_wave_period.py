"""Reproduce the geometry review and measure the field mode on one completed Slurm period."""

import argparse
import gzip
import json
import os
from pathlib import Path
import subprocess

from diagnose_harmonic import fit_period
from evolution_inputs import require
from review_evolution import (
    measure, read, read_newton_period, reference_positions, verify_parts,
)
from slurm_residual_segments import file_pin


def write(path, report):
    with path.open("x", encoding="utf-8") as file:
        json.dump(report, file, sort_keys=True, indent=2, allow_nan=False)
        file.write("\n")


def replay(directory, plan, *, observe_cell=None):
    case = read(directory / "case.json")
    native = read(directory / "result.json")
    prior = read(directory / "review.json")
    inputs = directory / "inputs.sha256"
    job = os.environ["SLURM_JOB_ID"]
    native_job = plan["native_job"]
    require(job != native_job and native_job == native["slurm_job"] == prior["native_job"]
            and native["case"] == prior["case"] == case and native["returncode"] == 0
            and native["timed_out"] is False and prior["passed"] is True,
            "independent replay of the exact accepted Slurm period")
    require(set(plan["files"]) == {"case.json", "inputs.sha256", "result.json", "review.json"}
            and all(file_pin(directory / name) == expected for name, expected in plan["files"].items()),
            "original input and review receipts")
    subprocess.run(["sha256sum", "--strict", "-c", inputs.name], cwd=directory, check=True,
                   stdout=subprocess.DEVNULL)
    require(len(os.sched_getaffinity(0)) == int(os.environ["SLURM_CPUS_PER_TASK"]) == 1,
            "one reserved independent review CPU")
    points, velocity = reference_positions(directory, case)
    with (directory / "stdout.gz").open("rb") as trace:
        verify_parts(trace, native["parts"], "stdout")
        science = measure(trace, case, native, points, velocity, 1, observe_cell=observe_cell)
        require(science["passed"] and science == {k: v for k, v in prior.items() if k not in ("case", "native_job")},
                "reproduced the exact archived physical review")
    return case, native, science


def publish(directory, output, case, native, science):
    inputs = directory / "inputs.sha256"
    with gzip.open(directory / "stdout.gz", "rb") as stream:
        harmonics = fit_period(stream, case, science, native)
    review_file = output / "review.json"
    origin_file = output / "origin.json"
    write(review_file, dict(case=case, native=native, physical=science))
    origin = dict(kind="slurm", native_job_id=native["slurm_job"], review_job_id=os.environ["SLURM_JOB_ID"],
                  input_manifest_sha256=file_pin(inputs)["sha256"],
                  native_stdout_sha256=native["stdout_sha256"],
                  review_sha256=file_pin(review_file)["sha256"])
    write(origin_file, origin)
    period = read_newton_period(directory / "case.json", review_file, inputs, origin_file)
    write(output / "period.json", period)
    write(output / "harmonics.json", dict(case=case, origin=origin, **harmonics))


def review(directory, plan, output):
    publish(directory, output, *replay(directory, plan))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    plan = read(args.plan)
    review(Path(plan["directory"]).resolve(strict=True), plan, args.output)


if __name__ == "__main__":
    main()
