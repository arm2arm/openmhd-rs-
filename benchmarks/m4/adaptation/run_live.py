#!/usr/bin/env python3
"""Stage two independent, pilot-gated Slurm comparisons with one release executable."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

from verify_density import LAYOUT
from verify_live import THREADS
from verify_owners import require


def configuration(group, name):
    """Return law, clock, stop, tasks, nodes, threads and prerequisite names."""
    require(group in ("live", "plain"), "unknown run group")
    pilot = name.startswith("pilot")
    dependencies = []
    if name in LAYOUT or name == "duo":
        ranks = LAYOUT[name][0] if name != "duo" else 2
        law = "live8" if group == "live" else "quarter"
        if not pilot:
            dependencies = ["prefix"] if name == "restart" else ["pilot", "pilot-fine", "pilot-mpi"]
        stop = "one" if pilot else "half" if name == "prefix" else "end"
    else:
        require(group == "live" and name in THREADS, "unknown grid pilot")
        law = {"coarse": "live4", "refined": "live16", "plain": "quarter"}[name.split("-")[0]]
        ranks, stop = 0, "one"
    clock = "fine" if "fine" in name else "mixed"
    nodes = 2 if ranks == 4 or name == "duo" else 1
    threads = THREADS[name] if group == "live" else 1
    return law, clock, stop, max(1, ranks), nodes, threads, dependencies


def driver_mode(tasks, threads):
    """Only numeric modes enter MPI. A standalone Rayon team must be explicit."""
    if tasks > 1:
        return str(threads)
    return "serial" if threads == 1 else f"rayon-{threads}"


def run(root, group, name):
    law, clock, stop, tasks, nodes, threads, _ = configuration(group, name)
    folder = root/group
    driver = root/"driver"
    require(sha256(driver.read_bytes()).hexdigest() == (root/"driver.sha256").read_text(),
            "driver changed")
    if stop != "one":
        serial = folder/"pilot"
        parallel = folder/"pilot-mpi"
        require((serial/"result").read_bytes() == (parallel/"result").read_bytes(),
                "pilot restart mismatch")
        diagnostic = [x for x in (parallel/"log").read_text().splitlines()
                      if not x.startswith("OWNER ")]
        require((serial/"log").read_text().splitlines() == diagnostic, "pilot trajectory")
    out = folder/name
    out.mkdir()
    job = os.environ["SLURM_JOB_ID"]
    actual = [int(os.environ[k]) for k in ("SLURM_NTASKS", "SLURM_NNODES", "SLURM_CPUS_PER_TASK")]
    require(actual == [tasks, nodes, threads], "Slurm resource mismatch")
    (out/"job").write_text(f"{job} {name} {nodes} {tasks}\n")
    (out/"threads").write_text(f"{threads}\n")
    source = "new" if name != "restart" else str(folder/"prefix/result")
    env = dict(os.environ, RAYON_NUM_THREADS=str(threads), OMP_NUM_THREADS="1",
               MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    launcher = ["srun", "--exact", "--kill-on-bad-exit=1", "--cpu-bind=cores",
                f"--nodes={nodes}", f"--ntasks={tasks}", f"--ntasks-per-node={tasks//nodes}",
                f"--cpus-per-task={threads}"]
    if tasks > 1:
        launcher.append("--mpi="+os.environ.get("OPENMHD_SLURM_MPI", "pmix_v4"))
    mode = driver_mode(tasks, threads)
    command = [*launcher, driver, mode, source, f"owner-density-{law}-{clock}-{stop}", "result"]
    with (out/"log").open("xb") as log, (out/"err").open("xb") as err:
        subprocess.run(command, cwd=out, env=env, stdout=log, stderr=err, check=True)
    require(not (out/"err").read_bytes() and (out/"result").stat().st_size, "failed run")
    if stop == "one":
        from verify_density import history
        from verify_live import fit_records
        rows = (out/"log").read_text().splitlines()
        blocks = history([s for s in rows if s.startswith("DENSITY ")], pilot=True)["blocks"]
        if law.startswith("live"):
            fit_records([s for s in rows if s.startswith("FIT ")], int(law[4:]), blocks)


def submit(root, driver, partition):
    root.mkdir()
    shutil.copy2(driver, root/"driver")
    (root/"driver.sha256").write_text(sha256((root/"driver").read_bytes()).hexdigest())
    # Freeze all code read by batch jobs before the first submission.
    for filename in ("run_live.py", "verify_owners.py", "verify_density.py", "verify_live.py",
                     "live_initial.py", "live_checkpoint.py", "reject_live.py"):
        shutil.copy2(Path(__file__).with_name(filename), root/filename)
    for group in ("plain", "live"):
        (root/group).mkdir()
        ids = {}
        for name in (list(LAYOUT)+["duo"] if group == "plain" else THREADS):
            _, _, _, tasks, nodes, threads, deps = configuration(group, name)
            command = ["sbatch", "--parsable", "--kill-on-invalid-dep=yes", "--time=00:55:00",
                       "--mem=6G", f"--nodes={nodes}", f"--ntasks={tasks}",
                       f"--ntasks-per-node={tasks//nodes}", f"--cpus-per-task={threads}",
                       f"--job-name=pm-{group}-{name}", f"--output={root}/%j.log"]
            if partition:
                command.append("--partition="+partition)
            if deps:
                command.append("--dependency=afterok:"+":".join(ids[d] for d in deps))
            action = [sys.executable, "-B", str(root/"run_live.py"), str(root), "--case", group, name]
            command.append("--wrap="+shlex.join(action))
            job = subprocess.check_output(command, text=True).strip().split(";")[0]
            require(job.isdigit(), "Slurm job ID")
            ids[name] = job
            (root/group/f"{name}.id").write_text(job+"\n")
            print(group, name, job, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--partition")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--driver", type=Path)
    mode.add_argument("--case", nargs=2)
    args = parser.parse_args()
    if args.case:
        run(args.root.resolve(), *args.case)
    else:
        submit(args.root.resolve(), args.driver, args.partition)
