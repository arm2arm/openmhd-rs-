"""Verify exact staged inputs and retain each held Slurm submission."""

import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def pin(path):
    data = path.read_bytes()
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("x") as stream:
        json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


def members(manifest):
    paths = {}
    for row in manifest.read_text().splitlines():
        match = re.fullmatch(r"([0-9a-f]{64}) [ *](.+)", row)
        require(match is not None, f"invalid record in {manifest.name}")
        digest, raw = match.groups()
        name = Path(raw)
        require(not name.is_absolute() and ".." not in name.parts and name.as_posix() == raw
                and name not in paths, f"unsafe or duplicate path in {manifest.name}")
        paths[name] = digest
    require(paths, f"empty input manifest {manifest.name}")
    return paths


def checked_members(root, manifest):
    paths = members(root / manifest)
    for name, digest in paths.items():
        path = root / name
        require(path.is_file() and path.resolve() == path and pin(path)["sha256"] == digest,
                f"changed or linked input {name}")
    return paths


def copied(source, target):
    require(not target.exists(), f"fresh destination for {target.name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def copy_manifest(source, target, manifest):
    for name in checked_members(source, manifest):
        copied(source / name, target / name)
    copied(source / manifest, target / manifest)
    checked_members(target, manifest)


def seal(root, manifest, paths):
    with (root / manifest).open("x") as out:
        for name in sorted(paths, key=str):
            out.write(f"{pin(root / name)['sha256']}  {name.as_posix()}\n")
    checked_members(root, manifest)


def queue():
    owner = pwd.getpwuid(os.getuid()).pw_name
    rows = subprocess.check_output(["squeue", "--noheader", "--user", owner, "--format=%i|%j|%T"], text=True)
    return [dict(zip(("id", "name", "state"), row.split("|", 2))) for row in rows.splitlines()]


def inactive(active, ids, names):
    require(all(row["id"].split("_")[0] not in ids and row["name"] not in names for row in active),
            "an original or replacement allocation is already active")


def submit(receipts, directory, name, script, args, cpus, memory, walltime, waits=(), *,
           node="nnew001", threads_per_core=None):
    command = ["sbatch", "--hold", "--parsable", "--no-requeue", "--partition=pilot",
               "--nodes=1", "--ntasks=1", f"--cpus-per-task={cpus}",
               f"--mem={memory}G", f"--time={walltime}", f"--job-name={name}",
               f"--chdir={directory}", f"--output={directory}/slurm-%j.out",
               f"--error={directory}/slurm-%j.err"]
    if node is not None:
        command.append(f"--nodelist={node}")
    if threads_per_core is not None:
        command.append(f"--threads-per-core={threads_per_core}")
    if waits:
        command.extend(["--kill-on-invalid-dep=yes", "--dependency=afterok:" + ":".join(waits)])
    command.extend([str(script), *map(str, args)])
    write(receipts / f"{name}.intent.json", {"arguments": command})
    result = subprocess.run(command, capture_output=True, text=True)
    job = result.stdout.strip().split(";", 1)[0]
    write(receipts / f"{name}.submit.json",
          {"job": job, "stdout": result.stdout, "stderr": result.stderr, "returncode": result.returncode})
    require(result.returncode == 0 and job.isdigit(), f"uncertain submission receipt for {name}")
    state = observed(job)
    write(receipts / f"{name}.held.json", state)
    require(state["JobId"] == job and state["JobName"] == name and state["JobState"] == "PENDING"
            and state["NumCPUs"] == str(cpus) and state["Requeue"] == "0"
            and state["ReqNodeList"] == (node or "(null)") and state["MinMemoryNode"] == f"{memory}G"
            and (threads_per_core is None or state["ReqB:S:C:T"].split(":")[-1] == str(threads_per_core)),
            f"unexpected held allocation for {name}")
    require(all(wait in state["Dependency"] for wait in waits), f"unexpected prerequisite for {name}")
    return job


def observed(job):
    answer = subprocess.check_output(["scontrol", "show", "job", "-o", job], text=True)
    return dict(word.split("=", 1) for word in answer.split() if "=" in word)


def release(receipts, mapping):
    active = {row["id"]: row for row in queue()}
    require(all(job in active and active[job]["state"] == "PENDING" for job in mapping.values()),
            "each exact replacement must still be held before release")
    for name, job in mapping.items():
        write(receipts / f"{name}.release-intent.json", {"job": job})
        result = subprocess.run(["scontrol", "release", job], capture_output=True, text=True)
        write(receipts / f"{name}.released.json",
              {"job": job, "stdout": result.stdout, "stderr": result.stderr, "returncode": result.returncode})
        require(result.returncode == 0, f"release of {job} was not acknowledged")
