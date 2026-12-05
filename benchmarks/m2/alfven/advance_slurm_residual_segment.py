"""Advance one independently authenticated Slurm residual-wave checkpoint."""

import argparse
import gzip
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from evolution_inputs import require
from oblique_wave import END
from review_evolution import RawLines, read
from slurm_residual_segments import file_pin, review_slurm_capture, slurm_identity, slurm_invocation
from stitch_residual_segments import read_segment, receipt
from submit_slurm_residual_array import submit, write


def manifest(path):
    files = {}
    for line in path.read_text().splitlines():
        digest, name = line.split("  ", 1)
        member = Path(name)
        require(member.parts and not member.is_absolute() and ".." not in member.parts and str(member) == name
                and member not in files and re.fullmatch(r"[a-f0-9]{64}", digest),
                "canonical input manifest member")
        files[member] = digest
    return files


def prepare(template, parent, destination, task, expected_receipt):
    """Prepare a fresh single-task stage without running the native solver."""
    prefix = Path("cases") / str(task)
    selected = template / prefix
    parent_file = parent / "verified.json"
    require(file_pin(parent_file) == expected_receipt, "authenticated parent receipt")
    previous = read(parent_file)
    case = read(selected / "case.json")
    origin = {key: previous[key] for key in ("array_id", "task", "job_id")}
    slurm_identity(origin)
    require(origin["task"] == task and previous["case"] == case and previous["whole_C02"] is False,
            "same registered task and scientific input")
    for key, name in (("checkpoint", "checkpoint.bin"), ("stdout", "stdout.raw"), ("stderr", "stderr.txt")):
        require(previous[key] == file_pin(parent / name), "original parent " + key)
    marker = receipt((parent / "stderr.txt").read_bytes())
    require(marker["last"] == previous["last"] and marker["finished"] is previous["finished"]
            and marker["time"].hex() == previous["end_time"]
            and previous["checkpoint"] == dict(bytes=marker["size"], sha256=marker["digest"]),
            "consistent native clock and sealed checkpoint")
    checkpoint = dict(slurm=origin, step=marker["last"], **previous["checkpoint"])
    finished = marker["finished"]
    require(0 < marker["time"] <= END and finished == (marker["time"] == END), "registered period endpoint")
    result = dict(parent=expected_receipt, checkpoint=checkpoint, time=marker["time"], finished=finished)
    if finished:
        return result

    old_request = read(selected / "segment.json")
    old_plan = read(selected / "expected.json")
    steps, seconds = old_request["steps"], old_request["seconds"]
    rate = previous["seconds"] / (marker["last"] - marker["first"])
    peak = max(rate, old_plan["peak_observed_seconds_per_step"])
    require(math.isfinite(peak) and rate > 0 and peak * steps < seconds,
            "observed native rate fits the registered next segment budget")
    request = dict(steps=steps, seconds=seconds, previous=checkpoint)
    args = slurm_invocation(case, request)

    destination.mkdir()
    entries = manifest(template / "inputs.sha256")
    updated = {
        Path("parents.json"), prefix / "segment.json", prefix / "expected.json",
        prefix / "parent-native.json", prefix / "previous.gz",
    }
    for member, digest in entries.items():
        if member in updated or (member.parts[0] == "cases" and prefix not in member.parents):
            continue
        target = destination / member
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(template / member, target)
        require(file_pin(target)["sha256"] == digest, "original registered " + str(member))
    directory = destination / prefix
    write(destination / "parents.json", [result])
    write(directory / "segment.json", request)
    write(directory / "expected.json", dict(start_time=marker["time"].hex(), parent_native=expected_receipt,
                                           peak_observed_seconds_per_step=peak))
    shutil.copyfile(parent_file, directory / "parent-native.json")
    with (parent / "checkpoint.bin").open("rb") as source, (directory / "previous.gz").open("xb") as packed:
        with gzip.GzipFile(filename="", mode="wb", fileobj=packed, compresslevel=1, mtime=0) as compressed:
            shutil.copyfileobj(source, compressed)

    members = sorted(path for path in destination.rglob("*") if path.is_file())
    with (destination / "inputs.sha256").open("x") as stream:
        for path in members:
            stream.write(f"{file_pin(path)['sha256']}  {path.relative_to(destination)}\n")
    receipt_env = dict(os.environ, PYTHONPATH=str(destination / "source"), OMP_NUM_THREADS="1",
                       OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    with TemporaryDirectory() as temporary:
        trial = Path(temporary)
        shutil.copytree(directory, trial, dirs_exist_ok=True)
        subprocess.run(["python3", "-B", str(destination / "replay.py"), str(destination), "--preflight"],
                       cwd=trial, env=receipt_env, check=True)
        preflight = read(trial / "preflight.json")
        require(preflight["executed_native"] is False and preflight["case"] == case
                and preflight["invocation"] == args and preflight["parent"] == checkpoint,
                "same selected program and checkpoint preflight")
    result.update(inputs=file_pin(destination / "inputs.sha256"), preflight=preflight, seconds_per_step=rate)
    return result


def launch(source, destination, task, array, digest, name):
    """Check a settled worker result and submit its one registered successor."""
    require(file_pin(source / "inputs.sha256")["sha256"] == digest
            and (source / "submission/job-id.txt").read_text().strip() == array,
            "original Slurm array and preflighted inputs")
    parent = source / "cases" / str(task)
    require((parent / "returncode.txt").read_text().strip() == "0", "original native worker finished successfully")
    outputs = manifest(parent / "output.sha256")
    required = {Path(name) for name in ("verified.json", "returncode.txt", "stdout.raw", "stderr.txt", "checkpoint.bin")}
    require(required <= outputs.keys()
            and all(len(member.parts) == 1 and file_pin(parent / member)["sha256"] == value
                    for member, value in outputs.items()), "closed worker output manifest")
    case, request = (read(parent / file) for file in ("case.json", "segment.json"))
    (stdout, stderr, _), native, origin = review_slurm_capture(parent, case, request["previous"])
    marker = receipt(stderr.read_bytes())
    with stdout.open("rb") as stream:
        raw = RawLines(stream)
        read_segment(raw.line, case, marker, float.fromhex(read(parent / "expected.json")["start_time"]))
        require(not raw.line() and raw.hash.hexdigest() == native["stdout_sha256"]
                and raw.size == native["native_stdout_bytes"] and dict(raw.counts) == native["counts"],
                "the original accepted native stage clock and records")
    result = prepare(source, parent, destination, task, origin["result"])
    result.update(original_array=array, output_manifest=file_pin(parent / "output.sha256"))
    write(destination.with_suffix(".decision.json"), result)
    if not result["finished"]:
        submit(destination, source / "submission/intent.json", name, result["inputs"]["sha256"], task=task)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("next_stage", type=Path)
    parser.add_argument("task", choices=(0, 1), type=int)
    parser.add_argument("array")
    parser.add_argument("input_sha256")
    parser.add_argument("name")
    args = parser.parse_args()
    launch(args.source.resolve(strict=True), args.next_stage.resolve(), args.task,
           args.array, args.input_sha256, args.name)
