"""Requeue the two original C03 reference inputs with the preflighted NumPy wheel."""

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


CASES = (
    ("blast64-timestep", "556", "8G", "00:30:00", "e0c90ae4aa4afb4ca2e917ee137b623dfac942b64337c00fdd419e283a6a53bc"),
    ("vortex128-spatial", "557", "12G", "02:10:00", "71f20d4516839060b6e696bc4ad64a6691c4cc29742c4afb539b819bb32258eb"),
)


def pin(path):
    body = path.read_bytes()
    return dict(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())


def require(value, reason):
    if not value:
        raise ValueError(reason)


def record(path, value):
    with path.open("x") as stream:
        json.dump(value, stream, sort_keys=True, indent=2)
        stream.write("\n")


def shell(*args):
    return subprocess.check_output(args, text=True)


def submit(out, name, memory, walltime, script, arguments, dependency=None):
    require(not shell("squeue", "-h", "-n", name, "-o", "%i").strip(), "a matching allocation is already live")
    out.mkdir()
    args = ["sbatch", "--parsable", "--hold", "--partition=pilot", "--nodes=1",
            "--ntasks=1", "--cpus-per-task=1", "--nodelist=nnew001", f"--time={walltime}",
            f"--mem={memory}", f"--job-name={name}", f"--chdir={out.parent}", f"--output={out}/slurm-%j.out"]
    if dependency:
        args += [f"--dependency=afterok:{dependency}", "--kill-on-invalid-dep=yes"]
    args.extend((str(script), *map(str, arguments)))
    record(out/"intent.json", dict(args=args, script=pin(script)))
    result = subprocess.run(args, text=True, capture_output=True)
    record(out/"issued.json", dict(stdout=result.stdout, stderr=result.stderr, returncode=result.returncode))
    result.check_returncode()
    job = result.stdout.split(";", 1)[0].strip()
    require(re.fullmatch(r"[1-9][0-9]*", job), "one actual Slurm ID")
    held = shell("scontrol", "show", "job", "-o", job)
    record(out/"held.json", dict(job=job, observed=held))
    require("JobState=PENDING Reason=JobHeldUser" in held, "verify a held allocation before release")
    subprocess.run(["scontrol", "write", "batch_script", job, out/"held.sbatch"], check=True, stdout=subprocess.DEVNULL)
    require(pin(out/"held.sbatch") == pin(script), "held job uses the original submitted script")
    return job


def verify_manifest(root, name):
    subprocess.run(["sha256sum", "--strict", "-c", name, "--quiet"], cwd=root, check=True)


def run(root, runtime, digest, preflight):
    require(pin(runtime/"site.sha256")["sha256"] == digest, "verified runtime manifest")
    job_state = shell("scontrol", "show", "job", "-o", preflight)
    require("JobState=COMPLETED" in job_state and "ExitCode=0:0" in job_state, "completed compute-node preflight")
    preflight_log = runtime/"preflight"/f"preflight-{preflight}.log"
    imports = [json.loads(body) for body in preflight_log.read_text().splitlines() if body.startswith("{")]
    require(len(imports) == 2 and all(r["job"] == preflight and r["numpy"] == "1.23.5"
                                    and r["passed"] is True for r in imports), "both original module inventories passed")
    stage = root/"c03-ct-wheel-runtime-recovery-20261205"
    stage.mkdir()
    original_reducers = root/"c03-ct-reference-extension-reducers-20261205"
    archive = root/"c03-ct-common-grid-reference-replay-20261205"
    record(stage/"preflight.json", dict(job=preflight, receipt=pin(preflight_log), manifest=digest, imports=imports))
    starter = stage/"reference.sbatch"
    starter.write_text("""#!/bin/bash
set -euo pipefail
stage=$1
runtime=$2
printf '%s  %s/site.sha256\n' "$3" "$runtime" | sha256sum --strict -c -
(cd "$runtime/site"; sha256sum --strict -c ../site.sha256 --quiet)
export PYTHONNOUSERSITE=1 PYTHONPATH="$runtime/site"
exec bash "$stage/slurm_ct_reference.sbatch" "$stage"
""")
    verify_manifest(original_reducers, "stage.sha256")
    parent_jobs = []
    for profile, original_id, memory, walltime, manifest in CASES:
        original = root/f"c03-ct-{profile}-newton-20261205"
        require(pin(original/"inputs.sha256")["sha256"] == manifest, "the exact original native inputs")
        verify_manifest(original, "inputs.sha256")
        verify_manifest(original/"output", "sha256.txt")
        require((original/"output/returncode.txt").read_text().strip() == "1"
                and "No module named 'numpy'" in (original/"output/launcher.stderr").read_text(),
                "original reference failed before its evolution because NumPy was unavailable")
        case = stage/profile
        case.mkdir()
        shutil.copytree(original/"input", case/"input")
        for name in ("slurm_ct_reference.sbatch", "inputs.sha256"):
            shutil.copyfile(original/name, case/name)
        verify_manifest(case, "inputs.sha256")
        job = submit(stage/f"native-{profile}", f"openmhd-c03-ct-wheel-{profile}", memory, walltime,
                     starter, (case, runtime, digest))
        parent_jobs.append((profile, original_id, job, memory, case))

    reducer_root = stage/"reducers"
    reducer_root.mkdir()
    shutil.copyfile(original_reducers/"review_ct_extension.py", reducer_root/"review_ct_extension.py")
    reducer = (original_reducers/"compare.sbatch").read_text()
    old = 'export PYTHONPATH="$candidate/input"'
    require(reducer.count(old) == 1, "known original reducer runtime initialization")
    new = ('runtime=$6\nprintf \'%s  %s/site.sha256\\n\' "$7" "$runtime" | sha256sum --strict -c -\n'
           '(cd "$runtime/site"; sha256sum --strict -c ../site.sha256 --quiet)\n'
           'export PYTHONNOUSERSITE=1 PYTHONPATH="$candidate/input:$runtime/site"')
    (reducer_root/"compare.sbatch").write_text(reducer.replace(old, new))
    for profile, original, job, _, case in parent_jobs:
        shutil.copytree(original_reducers/profile, reducer_root/profile)
        path = reducer_root/profile/"plan.json"
        plan = json.loads(path.read_bytes())
        require(plan["candidate_job"] == original and plan["candidate_manifest"] == pin(case/"inputs.sha256"),
                "identical candidate inputs and prior reduction plan")
        plan["candidate_job"] = job
        path.write_text(json.dumps(plan, sort_keys=True, indent=2)+"\n")
    with (reducer_root/"stage.sha256").open("x") as output:
        for path in sorted(p for p in reducer_root.rglob("*") if p.is_file()):
            if path.name != "stage.sha256":
                output.write(f"{pin(path)['sha256']}  {path.relative_to(reducer_root)}\n")
    verify_manifest(reducer_root, "stage.sha256")
    reducer_manifest = pin(reducer_root/"stage.sha256")["sha256"]
    releases = []
    for profile, original, job, memory, case in parent_jobs:
        reduction = submit(stage/f"reducer-{profile}", f"openmhd-c03-ct-wheel-reduce-{profile}", memory,
                           "00:25:00", reducer_root/"compare.sbatch",
                           (reducer_root, profile, archive, case, reducer_manifest, runtime, digest), job)
        releases.append(dict(profile=profile, original=original, native=job, reduction=reduction))
    record(stage/"releases.json", releases)
    for row in releases:
        for job in (row["native"], row["reduction"]):
            subprocess.run(["scontrol", "release", job], check=True)
    print(json.dumps(releases))


if __name__ == "__main__":
    parent, runtime, runtime_digest, preflight = sys.argv[1:]
    run(Path(parent), Path(runtime), runtime_digest, preflight)
