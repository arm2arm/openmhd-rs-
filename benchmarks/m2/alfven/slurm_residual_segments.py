"""Verify Slurm continuation inputs and link accepted checkpoint receipts."""

import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import shlex

from evolution_inputs import RIGID_REST_OPTION, require, sha, verify_selection
from evolution_segments import invocation, verify_previous


def slurm_identity(origin):
    require(set(origin) == {"array_id", "task", "job_id"}
            and all(isinstance(origin[k], str) and re.fullmatch(r"[1-9][0-9]*", origin[k])
                    for k in ("array_id", "job_id"))
            and type(origin["task"]) is int and origin["task"] >= 0, "native Slurm task identity")
    return f"slurm/{origin['job_id']}"


def slurm_invocation(case, request):
    previous = request["previous"]
    if previous is None or "slurm" not in previous:
        return invocation(case, request)
    require(set(previous) == {"slurm", "step", "bytes", "sha256"}
            and type(previous["step"]) is int and previous["step"] > 0
            and type(previous["bytes"]) is int and previous["bytes"] > 0
            and re.fullmatch(r"[0-9a-f]{64}", previous["sha256"]), "previous Slurm checkpoint identity")
    slurm_identity(previous["slurm"])
    args = invocation(case, dict(request, previous=None))
    mode_index = int(args[0] == RIGID_REST_OPTION)
    args[mode_index] = "resume-" + args[mode_index].removeprefix("evolve-")
    args.insert(-1, "previous.bin")
    return args


def file_pin(path):
    digest, length = hashlib.sha256(), 0
    require(path.is_file() and not path.is_symlink(), "original Slurm file " + path.name)
    with path.open("rb") as stream:
        for body in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(body)
            length += len(body)
    return dict(bytes=length, sha256=digest.hexdigest())


def check_submission(root, case, origin):
    folder = root / "submission"
    if (folder / "receipt.json").is_file():
        reply = json.loads((folder / "receipt.json").read_bytes())
        command = json.loads((folder / "intent.json").read_bytes())["argv"]
        rc, stdout = reply["returncode"], reply["stdout"]
    else:
        rc = int((folder / "returncode.txt").read_text())
        stdout = (folder / "stdout.txt").read_text()
        command = shlex.split((folder / "command.txt").read_text())
    array = origin["array_id"]
    require(type(rc) is int and rc == 0 and stdout.strip().split(";", 1)[0] == array
            and (folder / "job-id.txt").read_text().strip() == array, "original Slurm submission acknowledgement")
    require(command[0] == "sbatch" and f"--cpus-per-task={case['threads']}" in command
            and Path(command[-2]).name == "replay.sbatch" and Path(command[-1]).name == root.name,
            "original Slurm worker command and allocation")
    array_arg, = [arg for arg in command if arg.startswith("--array=")]
    bounds = array_arg.removeprefix("--array=").split("%", 1)[0].split("-")
    require(len(bounds) in (1, 2) and all(part.isdecimal() for part in bounds)
            and int(bounds[0]) <= origin["task"] <= int(bounds[-1]), "submitted Slurm array task")
    output_arg, = [arg for arg in command if arg.startswith("--output=")]
    log = Path(output_arg.removeprefix("--output=")).name.replace("%A", array).replace("%a", str(origin["task"]))
    return root / log


def verify_slurm_inputs(root, directory, case, log):
    manifest = root / "inputs.sha256"
    inputs = {}
    for line in manifest.read_text().splitlines():
        digest, name = line.split("  ", 1)
        path = Path(name)
        require(not path.is_absolute() and ".." not in path.parts and name not in inputs
                and re.fullmatch(r"[0-9a-f]{64}", digest), "canonical Slurm input inventory")
        inputs[name] = digest
    selected = directory.relative_to(root)
    proof = root / "runtime-proof.json"
    libraries = json.loads(proof.read_bytes())["result"]
    require(libraries["glibc"] == "glibc 2.35"
            and libraries["files"].keys() == {"ld-linux-x86-64.so.2", "libc.so.6", "libm.so.6", "libgcc_s.so.1"},
            "original sandbox runtime inventory")
    names = ("case.json", "segment.json", "catalog.gz", "catalog.json", "mesh-index.json",
             "evolution_inputs.py", "evolution_segments.py", "run.py", "program.gz", "expected.json")
    required = ({str(selected / name) for name in names} | {"replay.py", "replay.sbatch", "runtime-proof.json"}
                | {f"runtime/{name}" for name in libraries["files"]})
    required.update(name for name in inputs if name.startswith("source/"))
    if (directory / "previous.gz").exists():
        required.add(str(selected / "previous.gz"))
    require(required <= inputs.keys(), "complete Slurm input inventory")
    checked = set(log.read_text().splitlines())
    require(all(f"{name}: OK" in checked and file_pin(root / name)["sha256"] == inputs[name]
                for name in required), "verified staged Slurm inputs")
    require(all(file_pin(root / "runtime" / name) == expected
                for name, expected in libraries["files"].items()), "original sandbox library bytes")
    require(file_pin(directory / "run.py")["sha256"] == case["runner"]
            and file_pin(directory / "evolution_segments.py")["sha256"] == case["segment_runner"]
            and file_pin(directory / "program")["sha256"] == case["binary"], "unchanged native case sources and executable")
    require(sha(gzip.decompress((directory / "program.gz").read_bytes())) == case["binary"],
            "submitted native executable")
    verify_selection(case, (directory / "catalog.txt").read_bytes(),
                     (directory / "catalog.json").read_bytes(), (directory / "mesh-index.json").read_bytes())
    return file_pin(manifest), file_pin(proof)


def review_slurm_capture(directory, case, previous):
    root = directory.parent.parent
    require(directory.parent.name == "cases", "original Slurm case layout")
    worker = directory / "verified.json"
    completed = json.loads(worker.read_bytes())
    origin = dict(array_id=(root / "submission/job-id.txt").read_text().strip(),
                  task=completed["task"], job_id=completed["job_id"])
    slurm_identity(origin)
    require(completed.get("array_id", origin["array_id"]) == origin["array_id"]
            and directory.name == str(origin["task"]), "independent Slurm array and worker task link")
    log = check_submission(root, case, origin)
    manifest, runtime = verify_slurm_inputs(root, directory, case, log)
    request = json.loads((directory / "segment.json").read_bytes())
    require(json.loads((directory / "case.json").read_bytes()) == case == completed["case"]
            and request["previous"] == previous and request == completed["segment"]
            and completed["args"] == slurm_invocation(case, request), "same wave and checkpoint invocation")
    verify_previous(directory, previous)
    if previous is not None:
        body = gzip.decompress((directory / "previous.gz").read_bytes())
        require(len(body) == previous["bytes"] and sha(body) == previous["sha256"],
                "submitted parent checkpoint bytes")
    require(completed["runtime"] == "apptainer-original-glibc"
            and math.isfinite(completed["seconds"]) and 0 < completed["seconds"] <= request["seconds"],
            "native segment runtime and child wall time")
    parts = tuple(directory / name for name in ("stdout.raw", "stderr.txt", "checkpoint.bin"))
    for key, path in zip(("stdout", "stderr", "checkpoint"), parts):
        require(completed[key] == file_pin(path), "recorded original Slurm " + key)
    native = dict(stdout_sha256=completed["stdout"]["sha256"], native_stdout_bytes=completed["stdout"]["bytes"],
                  counts=completed["counts"])
    return parts, native, dict(slurm=origin, result=file_pin(worker), request=request, inputs=manifest,
                               runtime=runtime, allocation_log=file_pin(log))
