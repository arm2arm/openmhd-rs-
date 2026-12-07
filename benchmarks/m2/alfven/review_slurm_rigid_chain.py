"""Independently replay a Newton rigid-rest-frame checkpoint chain."""

import argparse
import os
from pathlib import Path

from evolution_inputs import COMPACT_PROJECTED_INITIAL, RIGID_REST_FRAME, require
from evolution_segments import invocation
from oblique_wave import END
from review_evolution import RawLines, measure, read, read_newton_period, reference_positions
from review_slurm_wave_period import write
from slurm_residual_segments import file_pin
from stitch_residual_segments import check_checkpoint, read_segment, receipt, stitch


ARTIFACTS = ("stdout.raw", "stderr.txt", "checkpoint.bin")
CALIBRATION_CHECKS = {"face_coverage", "gas_budget", "gcl", "mean_field", "positive", "projection"}


def append_capture(parts, chain, directory, recorded, marker, receipt_name):
    paths = tuple(directory / name for name in ARTIFACTS)
    require(all(path.is_file() and path.resolve() == path and file_pin(path) == recorded[name]
                for path, name in zip(paths, ARTIFACTS)),
            "original closed native capture")
    check_checkpoint(paths[-1], marker)
    parts.append(paths)
    chain.append(dict(job=recorded["job"], checkpoint=marker, receipt=file_pin(directory / receipt_name),
                      receipt_name=receipt_name))


def captures(calibration, period, segments):
    qualification = read(period / "qualification.json")
    case = read(calibration / "case.json")
    dispatch = read(calibration / "dispatch.json")
    native = read(calibration / "native.json")
    measured = read(calibration / "verification.json")
    plan = read(calibration / "plan.json")
    marker = receipt((calibration / "stderr.txt").read_bytes())
    original = file_pin(calibration / "inputs.sha256")
    require(case == qualification["case"] == measured["case"]
            and (case["n"], case["mesh"], case["motion"], case["frame"], case["cap_count"],
                 case["face_reconstruction"]) == (32, "jitter", "rigid", RIGID_REST_FRAME, 512,
                                                   COMPACT_PROJECTED_INITIAL)
            and case["wave"] in ("standing", "travelling") and case["threads"] == 4
            and dispatch["inputs"] == original and dispatch["source"] == case["source"]
            and qualification["native"] == dispatch["job"] == native["job"] == measured["native_job"]
            and qualification["review_job"] == measured["review_job"] == dispatch["review_job"]
            and qualification["review"] == file_pin(calibration / "verification.json")
            and measured["native"] == file_pin(calibration / "native.json")
            and native["arguments"] == plan["arguments"]
            and plan["request"] == dict(steps=2, seconds=1500, previous=None)
            and plan["executable"]["sha256"] == case["binary"]
            and (marker["first"], marker["last"], marker["parent"], marker["finished"]) == (0, 2, "-", False)
            and marker == measured["marker"] == qualification["parent"]
            and native["returncode"] == 0 and measured["passed"] is True
            and measured["full_period_complete"] is False
            and set(measured["checks"]) == CALIBRATION_CHECKS
            and all(value is True for value in measured["checks"].values()),
            "original independently reviewed two-step calibration")
    require(qualification["catalogues"] == file_pin(period / "science.sha256")
            and file_pin(calibration / "catalog.txt") == file_pin(period / "catalog.txt")
            and all(file_pin(calibration / name) == file_pin(period / name)
                    for name in ("catalog.json", "mesh-index.json")),
            "original qualified motion catalog and scientific metadata")
    parts, chain = [], []
    append_capture(parts, chain, calibration, dict(native["files"], job=native["job"]), marker, "native.json")
    previous_job = read(period / "admission/dispatch.json")["job"]
    launcher = file_pin(period / "period.sbatch")
    initial = invocation(case, dict(steps=qualification["steps"], seconds=case["seconds"], previous=None))
    arguments = [initial[0], "--time-stages", "resume-" + initial[1].removeprefix("evolve-"),
                 *initial[2:-1], "previous.bin", initial[-1]]
    for ordinal in range(1, segments+1):
        work = period / f"segment{ordinal:03d}"
        result = read(work / "result.json")
        request = read(work / "request.json")
        dispatch = read(work / "dispatch.json")
        launched = read(work / "native-exit.json")
        found = receipt((work / "stderr.txt").read_bytes())
        expected = dict(segment=ordinal, case=case, parent=marker, parent_job=previous_job,
                        steps=qualification["steps"], seconds=case["seconds"])
        require(request == result["request"] == expected
                and result["case"] == case and dispatch["launcher"] == launcher
                and dispatch["segment"] == ordinal and dispatch["role"] == "segment"
                and dispatch["depends"] == [previous_job]
                and result["job"] == dispatch["job"] == launched["job"]
                and result["arguments"] == launched["arguments"] == arguments
                and launched["returncode"] == result["returncode"] == 0 and result["passed"] is True
                and result["receipt"] == found and found["first"] == marker["last"]
                and found["parent"] == marker["digest"] and not marker["finished"]
                and marker["time"] < found["time"] <= END and found["finished"] is (found["time"] == END)
                and 0 < found["last"] - found["first"] <= request["steps"]
                and (found["finished"] or found["last"] - found["first"] == request["steps"]),
                "contiguous original Slurm checkpoint allocation")
        check_checkpoint(work / "previous.bin", marker)
        append_capture(parts, chain, work, dict(result["artifacts"], job=result["job"]), found, "result.json")
        marker, previous_job = found, dispatch["job"]
    ids = [row["job"] for row in chain]
    require(len(ids) == len(set(ids)) and all(job.isascii() and job.isdecimal() and job[0] != "0"
                                            for job in ids), "unique original Slurm allocation identities")
    return case, original, parts, chain


def replay(calibration, period, segments, output, workers, prefix_only):
    case, original, parts, chain = captures(calibration, period, segments)
    job = os.environ["SLURM_JOB_ID"]
    require(job.isascii() and job.isdecimal() and job[0] != "0" and job not in {row["job"] for row in chain}
            and len(os.sched_getaffinity(0)) == int(os.environ["SLURM_CPUS_PER_TASK"]) == workers,
            "distinct independent reviewer with the declared allocated workers")
    terminal = chain[-1]["checkpoint"]
    if prefix_only:
        time = 0.
        for (stdout, _, _), segment in zip(parts, chain):
            with stdout.open("rb") as stream:
                raw = RawLines(stream)
                time = read_segment(raw.line, case, segment["checkpoint"], time)
                require(not raw.line(), "closed prefix trace")
        require(time == terminal["time"], "observed prefix terminal clock")
        output.mkdir()
        write(output / "prefix.json", dict(job=job, case=case, chain=chain, time=time,
                                          accepted_steps=terminal["last"], full_period_evaluated=False))
        return
    require(terminal["finished"] and terminal["time"] == END and terminal["last"] >= case["cap_count"],
            "complete represented period required for physical review")
    output.mkdir()
    combined = output / "period.raw"
    assembled = stitch(case, parts, combined)
    positions, velocity = reference_positions(period, case)
    native = dict(stdout_sha256=assembled["sha256"], native_stdout_bytes=assembled["bytes"],
                  counts=assembled["counts"])
    with combined.open("rb") as stream:
        physical = measure(stream, case, native, positions, velocity, workers)
    report = output / "review.json"
    write(report, dict(schema="m2c-slurm-rigid-rest32-period-v1", case=case, job=job,
                       qualification=file_pin(period / "qualification.json"), chain=chain,
                       assembled=assembled, physical=physical, passed=physical["passed"]))
    require(physical["passed"] is True, "all independent full-period physical checks")
    origin = output / "origin.json"
    write(origin, dict(kind="slurm-chain", native_job_ids=[row["job"] for row in chain], review_job_id=job,
                       input_manifest_sha256=original["sha256"], native_stdout_sha256=assembled["sha256"],
                       review_sha256=file_pin(report)["sha256"]))
    write(output / "period.json", read_newton_period(calibration / "case.json", report,
                                                    calibration / "inputs.sha256", origin))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("calibration", type=Path)
    parser.add_argument("period", type=Path)
    parser.add_argument("segments", type=int)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--prefix-only", action="store_true")
    args = parser.parse_args()
    require(args.segments > 0 and 1 <= args.workers <= 4, "positive segment count and reviewer workers")
    replay(args.calibration.resolve(strict=True), args.period.resolve(strict=True), args.segments,
           args.output.resolve(), args.workers, args.prefix_only)


if __name__ == "__main__":
    main()
