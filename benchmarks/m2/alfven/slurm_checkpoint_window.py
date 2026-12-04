"""Run and independently review one frozen C02 checkpoint window on Slurm."""

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import time

from checkpoint_pair_data import file_pin
from checkpoint_window_case import capture, verify_inputs
from review_checkpoint_capture import pinned, replay
from review_checkpoint_window import SCHEMA, previous_state, read_checkpoint
from review_initial import require


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


def executable(case):
    runtime = read(Path("runtime-proof.json"))["result"]
    library_path = "/lib/x86_64-linux-gnu"
    loader = "/lib64/ld-linux-x86-64.so.2"
    libraries = {"ld-linux-x86-64.so.2", "libc.so.6", "libgcc_s.so.1", "libm.so.6"}
    require(runtime["glibc"] == "glibc 2.35" and set(runtime["files"]) == libraries,
            "original sandbox runtime inventory")
    for name in sorted(libraries):
        require(file_pin(Path("runtime") / name) == runtime["files"][name], "original runtime library " + name)
    rootfs = Path("sandbox")
    rootfs.mkdir()
    for folder in ("lib64", library_path[1:], "work", "dev", "proc", "sys", "tmp",
                   "etc", "run", "root", "home", "var/tmp"):
        (rootfs / folder).mkdir(parents=True, exist_ok=True)
    for name in sorted(libraries):
        shutil.copy2(Path("runtime") / name, rootfs / library_path[1:] / name)
    (rootfs / library_path[1:] / "ld-linux-x86-64.so.2").chmod(0o755)
    (rootfs / loader[1:]).symlink_to(library_path + "/ld-linux-x86-64.so.2")
    program = Path("program")
    binary = gzip.decompress(Path("program.gz").read_bytes())
    require(hashlib.sha256(binary).hexdigest() == case["binary"], "checkpoint-compatible original executable")
    with program.open("xb") as stream:
        stream.write(binary)
    program.chmod(0o700)
    env = (f"LC_ALL=C,OMP_NUM_THREADS=1,OPENBLAS_NUM_THREADS=1,"
           f"RAYON_NUM_THREADS={case['threads']},LD_LIBRARY_PATH={library_path}")
    command = ["apptainer", "exec", "--cleanenv", "--containall", "--no-eval", "--env", env,
               "--bind", f"{Path.cwd()}:/work", "--pwd", "/work", str(rootfs.resolve())]
    linked = subprocess.run([*command, loader, "--list", "/work/program"], capture_output=True,
                            timeout=30, text=True)
    with Path("linked.txt").open("x") as stream:
        stream.write(linked.stdout + linked.stderr)
    linked.check_returncode()
    for name in sorted(libraries - {"ld-linux-x86-64.so.2"}):
        require(f"{name} => {library_path}/{name} " in linked.stdout, "original-image library resolution")
    return [*command, "/work/program"]


def record_native(case, command, workflow):
    stdout, stderr = Path("stdout.raw"), Path("stderr.txt")
    start = time.monotonic()
    with stdout.open("xb") as out, stderr.open("xb") as err:
        try:
            rc = subprocess.run([*command, *case["args"]], stdout=out, stderr=err,
                                timeout=case["seconds"]).returncode
            timed_out = False
        except subprocess.TimeoutExpired:
            rc, timed_out = None, True
    seconds = time.monotonic() - start
    counts, digest = {}, hashlib.sha256()
    with stdout.open("rb") as source, Path("stdout.gz").open("xb") as dest:
        with gzip.GzipFile(filename="", fileobj=dest, mode="wb", mtime=0) as compressed:
            for line in source:
                digest.update(line)
                compressed.write(line)
                tags = line.split(None, 1)
                if tags:
                    tag = tags[0].decode("ascii", errors="replace")
                    counts[tag] = counts.get(tag, 0) + 1
    return dict(case=case, workflow=workflow, returncode=rc, timed_out=timed_out,
                seconds=seconds, counts=counts, stdout_sha256=digest.hexdigest(),
                stderr_sha256=file_pin(stderr)["sha256"], native_stdout_bytes=stdout.stat().st_size,
                compression=file_pin(Path("stdout.gz")), peak_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                runtime="apptainer-original-glibc")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    case = read(Path("case.json"))
    plan_path = Path("review-plan.json")
    plan = read(plan_path)
    require(file_pin(Path("case.json")) == plan["case"]
            and file_pin(Path("catalog.txt")) == plan["catalog"],
            "registered C02 case and generator catalog")
    for name, identity in plan["readers"].items():
        require(Path(name).name == name and name.endswith(".py"), "registered replay module name")
        pinned(Path(name), identity)
    verify_inputs(case)
    parent = pinned(Path("parent.bin"), plan["parent"]["checkpoint"])
    prior = json.loads(pinned(Path("parent-review.json"), plan["parent"]["review"]))
    continuation = read(Path("verified-parent.json"))
    pairs = continuation["pairs"]
    require(continuation["schema"] == "openmhd-c02-newton-continuation-parent-v1"
            and continuation["checkpoint"] == plan["parent"]["checkpoint"]
            and continuation["next_window"] == case["window"] and continuation["wave"] == case["wave"]
            and continuation["endpoint"] == prior["checkpoint"]["time"]
            and [pair["levels"] for pair in pairs] == [[8, 9], [9, 10]]
            and pairs[0]["inputs"]["fine"] == pairs[1]["inputs"]["coarse"]
            and pairs[1]["inputs"]["fine"]["checkpoint_sha256"] == plan["parent"]["checkpoint"]["sha256"]
            and pairs[1]["inputs"]["fine"]["review_sha256"] == plan["parent"]["review"]["sha256"],
            "same certified preceding continuation")
    previous_state(read_checkpoint(parent, case), prior, case)
    command = executable(case)
    if args.preflight:
        write(Path("preflight.json"), dict(case=case, parent=file_pin(Path("parent.bin")),
              reader=file_pin(plan_path), loader=file_pin(Path("linked.txt")), executed_native=False))
        return
    job = os.environ["SLURM_JOB_ID"]
    threads = case["threads"]
    require(job.isdecimal() and len(os.sched_getaffinity(0)) == threads
            and int(os.environ["SLURM_CPUS_PER_TASK"]) == threads == plan["workers"]
            and int(os.environ["SLURM_NTASKS"]) == 1, "same declared native and review allocation")
    workflow = f"slurm/{job}"
    native = record_native(case, command, workflow)
    write(Path("result.json"), native)
    captured = capture(case, native)
    write(Path("checkpoint.json"), captured)
    require(captured["complete"] is True, "complete physical C02 checkpoint window")
    start = time.monotonic()
    report, _ = replay(Path.cwd(), plan)
    review = dict(schema=SCHEMA, passed=True, whole_C02=False, workflow=workflow,
                  review_seconds=time.monotonic() - start, input_plan_sha256=file_pin(plan_path)["sha256"], **report)
    write(Path("review.json"), review)
    write(Path("verified.json"), dict(workflow=workflow, review=file_pin(Path("review.json")),
          native=file_pin(Path("result.json")), capture=file_pin(Path("checkpoint.json")),
          pair_records=review["pair_records"], checkpoint=captured["checkpoint"], passed=True, whole_C02=False))


if __name__ == "__main__":
    main()
