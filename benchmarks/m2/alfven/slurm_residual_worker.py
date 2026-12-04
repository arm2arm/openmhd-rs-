"""Resume one registered C02 residual wave from a verified Slurm parent."""

import argparse
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from evolution_inputs import require, verify_selection
from evolution_segments import verify_previous
from oblique_wave import END
from review_evolution import RawLines, read
from slurm_residual_segments import file_pin, slurm_identity, slurm_invocation
from slurm_wave_runtime import executable
from stitch_residual_segments import check_checkpoint, read_segment, receipt


def unpack(source, destination):
    with gzip.open(source, "rb") as packed, destination.open("xb") as stream:
        shutil.copyfileobj(packed, stream)


def inputs():
    case = read(Path("case.json"))
    request = read(Path("segment.json"))
    plan = read(Path("expected.json"))
    previous = request["previous"]
    require(previous is not None and "slurm" in previous, "verified Slurm parent required")
    origin = previous["slurm"]
    slurm_identity(origin)
    parent_receipt = Path("parent-native.json")
    parent = read(parent_receipt)
    require(file_pin(parent_receipt) == plan["parent_native"]
            and parent["case"] == case and parent["array_id"] == origin["array_id"]
            and parent["task"] == origin["task"] and parent["job_id"] == origin["job_id"]
            and parent["last"] == previous["step"] and parent["finished"] is False
            and parent["checkpoint"] == {key: previous[key] for key in ("bytes", "sha256")}
            and parent["end_time"] == plan["start_time"], "same original continuation and endpoint")
    start = float.fromhex(plan["start_time"])
    require(0 < start < END, "parent lies inside the original wave period")
    require(file_pin(Path("run.py"))["sha256"] == case["runner"]
            and file_pin(Path("evolution_segments.py"))["sha256"] == case["segment_runner"],
            "registered native capture sources")
    unpack(Path("catalog.gz"), Path("catalog.txt"))
    unpack(Path("previous.gz"), Path("previous.bin"))
    verify_previous(Path.cwd(), previous)
    verify_selection(case, Path("catalog.txt").read_bytes(),
                     Path("catalog.json").read_bytes(), Path("mesh-index.json").read_bytes())
    return case, request, plan, start, slurm_invocation(case, request)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("--preflight", action="store_true")
    cli = parser.parse_args()
    case, request, plan, start, args = inputs()
    command = executable(case, cli.runtime)
    if cli.preflight:
        with Path("preflight.json").open("x") as stream:
            json.dump(dict(case=case, invocation=args, parent=request["previous"],
                           loader=file_pin(Path("linked.txt")), executed_native=False),
                      stream, indent=2, sort_keys=True)
            stream.write("\n")
        return

    origin = dict(array_id=os.environ["SLURM_ARRAY_JOB_ID"], job_id=os.environ["SLURM_JOB_ID"],
                  task=int(os.environ["SLURM_ARRAY_TASK_ID"]))
    slurm_identity(origin)
    threads = case["threads"]
    require(threads == len(os.sched_getaffinity(0)) == int(os.environ["SLURM_CPUS_PER_TASK"])
            and int(os.environ["SLURM_NTASKS"]) == 1, "registered solver allocation")
    stderr, stdout, state = map(Path, ("stderr.txt", "stdout.raw", "checkpoint.bin"))
    begin = time.monotonic()
    with stdout.open("xb") as out, stderr.open("xb") as log:
        subprocess.run([*command, *args], stdout=out, stderr=log,
                       timeout=request["seconds"], check=True)
    seconds = time.monotonic() - begin
    marker = receipt(stderr.read_bytes())
    previous = request["previous"]
    accepted = marker["last"] - marker["first"]
    require(marker["first"] == previous["step"] and marker["parent"] == previous["sha256"]
            and (accepted <= request["steps"] if marker["finished"] else accepted == request["steps"]),
            "complete accepted-step window with the selected parent")
    check_checkpoint(state, marker)
    with stdout.open("rb") as stream:
        raw = RawLines(stream)
        end = read_segment(raw.line, case, marker, start)
        require(not raw.line(), "unexpected bytes after the accepted segment")
        trace = dict(bytes=raw.size, sha256=raw.hash.hexdigest())
        counts = dict(raw.counts)

    result = dict(**origin, case=case, segment=request, args=args, seconds=seconds, counts=counts, stdout=trace,
                  stderr=file_pin(stderr), checkpoint=dict(bytes=marker["size"], sha256=marker["digest"]),
                  end_time=end.hex(), last=marker["last"], finished=marker["finished"],
                  runtime="apptainer-original-glibc", parent_native=plan["parent_native"], whole_C02=False)
    with Path("verified.json").open("x") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
