"""Schedule the next B01 controller from the previous window's actual Slurm jobs."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess

from advance_b01_slurm import closed_frame
from checkpoint_pair_data import file_pin
from evolution_inputs import require
from review_b01_period import WAVES
from slurm_b01_window import read, write


def slurm_fields(job):
    body = subprocess.check_output(["scontrol", "-o", "show", "job", job], text=True)
    return dict(re.findall(r"(?:^| )(\w+)=([^ ]+)", body))


def previous_frames(previous, wave, window, reader_pins):
    prepared_path = previous / "prepared.json"
    prepared = read(prepared_path)
    submitted = read(previous / "submissions.json")
    labels = [f"{wave}-{boost}" for boost in range(3)]
    identifiers = submitted["jobs"]
    require(set(identifiers) == set(prepared["cases"]) == set(labels)
            and submitted["plan"] == file_pin(prepared_path)
            and prepared["parent"] == file_pin(previous / "parent-window.json")
            and (prepared["wave"], prepared["window"]) == (wave, window),
            "the original three prepared and submitted B01 frames")
    parent = read(previous / "parent-window.json")
    require(parent["passed"] is True and parent["complete"] is False
            and (parent["wave"], parent["window"]) == (wave, window - 1),
            "the completed preceding window released this continuation")
    require(len(set(identifiers.values())) == 3 and all(re.fullmatch(r"[1-9][0-9]*", job) for job in identifiers.values()),
            "distinct original Slurm job identities")
    active = subprocess.check_output(["squeue", "--noheader", "--format=%i|%T"], text=True)
    observed = dict(row.split("|", 1) for row in active.splitlines())
    live, completed = [], []
    for boost, label in enumerate(labels):
        job = identifiers[label]
        stage = previous / "cases" / label
        inputs = stage / "inputs"
        manifest = file_pin(stage / "inputs.sha256")
        intent = stage / "submit-intent.json"
        receipt = read(stage / "submit.json")
        case = read(inputs / "case.json")
        plan = read(inputs / "review-plan.json")
        require(manifest == prepared["cases"][label] == read(intent)["inputs"]
                and receipt["intent"] == file_pin(intent) and receipt["job_id"] == job
                and receipt["returncode"] == 0 and plan["case"] == file_pin(inputs / "case.json")
                and (case["wave"], case["window"], case["boost"]) == (wave, window, boost),
                "the original recorded frame inputs and allocation")
        require(all(file_pin(inputs / name) == plan["readers"][name] == pins for name, pins in reader_pins.items()),
                "the reviewed previous reader modules")
        state = observed.get(job)
        if state in ("PENDING", "RUNNING", "COMPLETING"):
            fields = slurm_fields(job)
            require(fields["JobId"] == job and fields["WorkDir"] == str(stage)
                    and fields["Command"] == str(stage / "window.sbatch"), "the actual native frame worker")
            live.append(job)
        else:
            closed_frame(previous, label, job)
            completed.append(job)
    return dict(wave=wave, window=window, jobs=identifiers, active=live, completed=completed,
                prepared=file_pin(prepared_path), submitted=file_pin(previous / "submissions.json"))


def submit(controller, previous, destination, checked):
    wave, window = checked["wave"], checked["window"] + 1
    name = f"openmhd-m2c-b01-prepare-{wave}-w{window:02d}"
    work = controller / f"handoff-{wave}-w{window:02d}"
    require(not destination.exists()
            and not subprocess.check_output(["squeue", "--noheader", f"--name={name}", "--format=%i"], text=True).strip(),
            "a fresh B01 next-window allocation and destination")
    work.mkdir()
    args = ["sbatch", "--parsable", "--hold", "--nodes=1", "--ntasks=1", "--partition=pilot", "--nodelist=nnew001",
            "--cpus-per-task=1", "--mem=2G", "--time=25:00", "--kill-on-invalid-dep=yes", f"--job-name={name}",
            f"--chdir={controller}", f"--output={work / 'advance-%j.out'}", f"--error={work / 'advance-%j.err'}"]
    dependency = ":".join(checked["active"])
    if dependency:
        args.append("--dependency=afterok:" + dependency)
    worker = controller / "advance.sbatch"
    args.extend([str(worker), str(controller), wave, str(previous), str(destination), "--exact-rounding"])
    write(work / "intent.json", dict(args=args, previous=checked, controller=file_pin(controller / "controller.sha256")))
    returned = subprocess.run(args, cwd=controller, capture_output=True, text=True)
    job = returned.stdout.strip().split(";", 1)[0]
    write(work / "submit.json", dict(returncode=returned.returncode, stdout=returned.stdout, stderr=returned.stderr))
    require(returned.returncode == 0 and re.fullmatch(r"[1-9][0-9]*", job), "an acknowledged B01 controller allocation")
    stored = work / "stored.sbatch"
    subprocess.run(["scontrol", "write", "batch_script", job, str(stored)], check=True, capture_output=True)
    fields = slurm_fields(job)
    dependency_field = fields["Dependency"]
    actual = [] if dependency_field == "(null)" else [value.split("(")[0] for value in dependency_field.split(",")]
    expected = [f"afterok:{ident}" for ident in checked["active"]]
    require(stored.read_bytes() == worker.read_bytes()
            and fields["JobId"] == job and fields["JobName"] == name and fields["Priority"] == "0"
            and actual == expected and fields["JobState"] == "PENDING" and fields["NumCPUs"] == "1"
            and fields["MinMemoryNode"] == "2G" and fields["TimeLimit"] == "00:25:00"
            and fields["WorkDir"] == str(controller) and fields["Command"] == str(worker)
            and fields["StdOut"] == str(work / f"advance-{job}.out")
            and fields["StdErr"] == str(work / f"advance-{job}.err"), "the held controller script and prerequisite binding")
    write(work / "verified-held.json", dict(job=job, previous=checked, dependency=fields["Dependency"],
                                           stored_script_matches=True))
    subprocess.run(["scontrol", "release", job], check=True, capture_output=True)
    write(work / "released.json", dict(job=job, released_utc=datetime.now(timezone.utc).isoformat()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("controller", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("wave", choices=WAVES)
    parser.add_argument("window", type=int)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    controller = args.controller.resolve()
    previous = args.previous.resolve()
    destination = args.destination.resolve()
    subprocess.run(["sha256sum", "--quiet", "--strict", "-c", "controller.sha256"], cwd=controller, check=True)
    upgrade = read(controller / "exact_rounding_sources.json")["files"]
    require(set(upgrade) == {"fourier_cell.py", "initial_geometry.py"}
            and all(file_pin(controller / name) == pins["replacement"] for name, pins in upgrade.items()),
            "the verified replacement reader pair")
    checked = previous_frames(previous, args.wave, args.window, {name: pin["previous"] for name, pin in upgrade.items()})
    if args.preflight:
        print(json.dumps(checked, sort_keys=True))
    else:
        submit(controller, previous, destination, checked)


if __name__ == "__main__":
    main()
