"""Bind a residual-wave array submission to its checked input tree and worker."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess

from evolution_inputs import require
from slurm_residual_segments import file_pin


def write(path, data):
    with path.open("x") as stream:
        json.dump(data, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


def rebound(original, stage, name, task=None):
    require(original[0] == "sbatch" and Path(original[-2]).name == "replay.sbatch"
            and "--parsable" in original and original[1:-2].count("--hold") <= 1,
            "original residual array invocation")
    changes = {"--job-name": name, "--chdir": str(stage), "--output": str(stage / "evolve-%A_%a.log")}
    options = [arg for arg in original[1:-2] if arg != "--hold"]
    if task is not None:
        selectors = [arg.split("=", 1)[1] for arg in options if arg.startswith("--array=")]
        require(len(selectors) == 1, "one registered Slurm array")
        bounds = selectors[0].split("%", 1)[0].split("-")
        require(len(bounds) in (1, 2) and all(bound.isdecimal() for bound in bounds)
                and type(task) is int and int(bounds[0]) <= task <= int(bounds[-1]),
                "the selected task must belong to the registered array")
        changes["--array"] = str(task)
    require(all(sum(arg.startswith(key + "=") for arg in options) == 1 for key in changes),
            "one original job name, working directory and output argument")
    rebound_options = [f"{key}={changes[key]}" if (key := arg.split("=", 1)[0]) in changes else arg
                       for arg in options]
    return ["sbatch", *rebound_options, "--hold", str(stage / "replay.sbatch"), str(stage)]


def submit(stage, previous, name, expected_manifest, *, task=None):
    manifest = file_pin(stage / "inputs.sha256")
    require(manifest["sha256"] == expected_manifest, "the frozen residual-wave input manifest")
    subprocess.run(["sha256sum", "--quiet", "--strict", "-c", "inputs.sha256"], cwd=stage, check=True)
    require(not any((folder / "verified.json").exists() for folder in (stage / "cases").iterdir()),
            "fresh residual-wave output destinations")
    found = subprocess.run(["squeue", "--noheader", f"--name={name}", "--format=%i"],
                           capture_output=True, text=True, check=True)
    require(not found.stdout.strip(), "one active submission per selected recovery")

    original = json.loads(previous.read_bytes())["argv"]
    if task is not None:
        require({item.name for item in (stage / "cases").iterdir()} == {str(task)},
                "one prepared task in the resumed allocation")
    command = rebound(original, stage, name, task)
    record = stage / "submission"
    record.mkdir()
    script = stage / "replay.sbatch"
    script_identity = file_pin(script)
    intent = record / "intent.json"
    write(intent, dict(argv=command, inputs=manifest, batch_script=script_identity, previous_intent=file_pin(previous),
                       utc=datetime.now(timezone.utc).isoformat()))
    reply = subprocess.run(command, cwd=stage, capture_output=True, text=True)
    write(record / "receipt.json", dict(returncode=reply.returncode, stdout=reply.stdout,
                                       stderr=reply.stderr, intent=file_pin(intent)))
    job = reply.stdout.strip().split(";", 1)[0]
    require(reply.returncode == 0 and re.fullmatch(r"[1-9][0-9]*", job) is not None,
            "acknowledged held residual-wave submission")
    (record / "job-id.txt").write_text(job + "\n")
    print(f"Held array {job}", flush=True)

    stored = record / "scheduler-batch-script.sh"
    subprocess.run(["scontrol", "write", "batch_script", job, str(stored)],
                   cwd=stage, capture_output=True, text=True, check=True)
    observed = subprocess.run(["scontrol", "-o", "show", "job", job],
                              check=True, capture_output=True, text=True).stdout
    fields = [dict(word.split("=", 1) for word in line.split() if "=" in word)
              for line in observed.splitlines() if line.strip()]
    require(file_pin(stored) == script_identity and fields
            and all(row.get("JobState") == "PENDING" and row.get("Reason") == "JobHeldUser"
                    and row.get("WorkDir") == str(stage) and Path(row["StdOut"]).parent == stage
                    and row.get("Command") == str(script)
                    and (task is None or row.get("ArrayTaskId") == str(task)) for row in fields),
            "held scheduler script, command, working directory and log location match the checked stage")
    write(record / "scheduler-verification.json",
          dict(array_job=job, stored_batch_script=file_pin(stored), inputs=manifest,
               worker=script.name, stage=stage.name, held=True))
    released = subprocess.run(["scontrol", "release", job], check=True, capture_output=True, text=True)
    write(record / "release.json", dict(array_job=job, returncode=released.returncode,
                                       utc=datetime.now(timezone.utc).isoformat()))
    print(f"Released array {job} after checking the stored worker", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("previous_intent", type=Path)
    parser.add_argument("name")
    parser.add_argument("input_sha256")
    args = parser.parse_args()
    submit(args.stage.resolve(strict=True), args.previous_intent, args.name, args.input_sha256)
