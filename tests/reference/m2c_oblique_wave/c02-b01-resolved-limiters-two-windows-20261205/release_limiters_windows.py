"""Release two standing-wave windows under the registered B01 comparison gates."""

import argparse
import os
from pathlib import Path
import re
import subprocess

from advance_b01_slurm import closed_frame, prepare, submit
from checkpoint_pair_data import file_pin
from evolution_inputs import RESOLVED_LIMITERS_CHECKPOINT_MODE, require
from oblique_wave import END
from review_b01_period import review_frame
from review_boost import deforming_pair
from review_split_boost_step import compare_steps
from slurm_b01_window import read, write


FIRST_STEP_JOBS = ("570", "571", "572")
FIRST_STEP_PAIR = "573"
LABELS = tuple(f"standing-{boost}" for boost in range(3))


def verify_manifest(root, name):
    subprocess.run(["sha256sum", "--strict", "-c", name, "--quiet"], cwd=root, check=True)


def schedule(root, phase, parents):
    """Retain the held child script and its exact after-success parents."""
    manifest = file_pin(root/"controller.sha256")
    release = root/f"controller-{phase}"
    release.mkdir()
    script = root/"limiters_window_controller.sbatch"
    name = f"openmhd-b01-limiters-window-{phase}"
    require(len(parents) == len(set(parents))
            and all(re.fullmatch(r"[1-9][0-9]*", job) for job in parents), "actual prerequisite allocations")
    require(not subprocess.check_output(
        ["squeue", "--noheader", f"--name={name}", "--format=%i"], text=True
    ).strip(), "one allocation per resolved-limiters window controller")
    args = ["sbatch", "--parsable", "--hold", "--partition=pilot", "--nodelist=nnew001",
            "--nodes=1", "--ntasks=1", "--cpus-per-task=1", "--mem=2G", "--time=00:20:00",
            "--kill-on-invalid-dep=yes", "--dependency=afterok:"+":".join(parents),
            f"--job-name={name}", f"--chdir={root}", f"--output={release}/slurm-%j.out",
            str(script), str(root), manifest["sha256"], phase]
    write(release/"intent.json", dict(args=args, prerequisites=parents, script=file_pin(script)))
    result = subprocess.run(args, capture_output=True, text=True)
    write(release/"issued.json", dict(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
    result.check_returncode()
    job = result.stdout.strip().split(";", 1)[0]
    require(re.fullmatch(r"[1-9][0-9]*", job) is not None, "one acknowledged controller job")
    state = subprocess.check_output(["scontrol", "show", "job", "-o", job], text=True)
    fields = dict(re.findall(r"(?:^| )(\w+)=([^ ]+)", state))
    deps = [entry.split("(")[0] for entry in fields["Dependency"].split(",")]
    require(fields["JobState"] == "PENDING" and fields["Priority"] == "0"
            and fields["JobId"] == job and fields["Command"] == str(script)
            and fields["NumCPUs"] == "1"
            and deps == [f"afterok:{parent}" for parent in parents], "original held job and gate binding")
    stored = release/"stored.sbatch"
    subprocess.run(["scontrol", "write", "batch_script", job, str(stored)],
                   check=True, stdout=subprocess.DEVNULL)
    require(file_pin(stored) == file_pin(script), "original Slurm-stored controller script")
    write(release/"verified.json", dict(job=job, prerequisites=parents, state=fields["JobState"],
                                       script=file_pin(script), dependency=fields["Dependency"]))
    subprocess.run(["scontrol", "release", job], check=True)
    return job


def first_step_proof(root):
    plan = read(root/"release.json")
    gate = Path(plan["first_step_stage"])
    require(file_pin(gate/"inputs.sha256") == plan["first_step_inputs"], "original first-step stage")
    verify_manifest(gate, "inputs.sha256")
    pair_dir = gate/"runs"/FIRST_STEP_PAIR
    verify_manifest(pair_dir, "sha256.txt")
    pair = read(pair_dir/"summary.json")
    require(pair["schema"] == "m2c-b01-resolved-limiters-first-step-v1"
            and pair["workflow"] == f"slurm/{FIRST_STEP_PAIR}" and pair["passed"] is True
            and pair["parents"] == list(FIRST_STEP_JOBS), "registered first-step boost qualification")
    reports = []
    for boost, job in enumerate(FIRST_STEP_JOBS):
        frame = gate/"runs"/job
        verify_manifest(frame, "sha256.txt")
        review, native = read(frame/"review.json"), read(frame/"native.json")
        require(review["workflow"] == native["workflow"] == f"slurm/{job}"
                and native["case"] == review["case"] and native["returncode"] == 0
                and native["timed_out"] is False
                and (review["case"]["source"], review["case"]["binary"], review["case"]["catalog_sha256"])
                == (plan["first_step_source"], plan["first_step_binary"], plan["catalog_sha256"])
                and review["case"]["args"] == ["metric-event-split-resolved-limiters-step", "standing",
                                               "catalog.txt", "4", "128", "8", str(boost)]
                and review["raw_sha256"] == native["stdout_sha256"] == file_pin(frame/"stdout.raw")["sha256"],
                "original reviewed resolved-limiters first-step frame")
        reports.append(review)
    results = [compare_steps(reports[0], row) for row in reports[1:]]
    require(pair["results"] == results and all(r["passed"] is True for r in results),
            "reproduced both original first-step boost comparisons")
    return dict(job=FIRST_STEP_PAIR, sources=list(FIRST_STEP_JOBS), summary=file_pin(pair_dir/"summary.json"),
                results=results, passed=True)


def launch_first(root):
    gate = first_step_proof(root)
    release = read(root/"release.json")
    first = root/"window1"
    write(first/"parent-window.json", gate)
    write(first/"prepared.json", dict(wave="standing", window=1, cases=release["cases"],
                                      parent=file_pin(first/"parent-window.json")))
    submit(first)
    jobs = read(first/"submissions.json")["jobs"]
    schedule(root, "advance", [jobs[label] for label in LABELS])


def launch_second(root):
    second = root/"window2"
    decision = prepare(root/"window1", "standing", second)
    require(decision["passed"] is True and decision["window"] == 1 and decision["end"] == END/128,
            "both standing boost comparisons passed at the original first-window time")
    submit(second)
    jobs = read(second/"submissions.json")["jobs"]
    schedule(root, "close", [jobs[label] for label in LABELS])


def close_second(root):
    second = root/"window2"
    submitted = read(second/"submissions.json")
    require(submitted["plan"] == file_pin(second/"prepared.json"), "original second-window submissions")
    jobs = submitted["jobs"]
    frames = [closed_frame(second, label, jobs[label]) for label in LABELS]
    for boost, (_, _, report, verified, parent) in enumerate(frames):
        review_frame(report, verified["review"], "standing", boost, 2, parent, RESOLVED_LIMITERS_CHECKPOINT_MODE)
    base = frames[0][2]
    results = [deforming_pair(base, row[2]) for row in frames[1:]]
    start, end = base["initial"]["time"], base["final"]["time"]
    passed = all(row["passed"] is True for row in results) and (start, end) == (END/128, END/64)
    write(root/"standing-through-second-window.json", dict(start=start, end=end, jobs=jobs, results=results,
                                                           passed=passed, whole_B01=False))
    return 0 if passed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("phase", choices=("queue", "launch", "advance", "close"))
    args = parser.parse_args()
    root = args.stage.resolve()
    verify_manifest(root, "controller.sha256")
    os.environ.pop("PYTHONPATH", None)
    if args.phase == "queue":
        print(schedule(root, "launch", [FIRST_STEP_PAIR]))
    elif args.phase == "launch":
        launch_first(root)
    elif args.phase == "advance":
        launch_second(root)
    else:
        raise SystemExit(close_second(root))
