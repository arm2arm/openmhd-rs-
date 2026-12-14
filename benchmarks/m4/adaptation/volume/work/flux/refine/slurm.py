"""Queue paired four-worker controls on two nodes using a verified release binary."""
import argparse
import json
import lzma
import os
from pathlib import Path
import shlex
import subprocess
import sys

from archive import CASES, SOURCE, require, sha, verify

HERE = Path(__file__).resolve().parent


def release(binary, manifest):
    record = json.loads(manifest.read_bytes())
    require(record["source"] == SOURCE and record["passed"] is True and
            record["binary_sha256"] == sha(binary.read_bytes()), "unverified release")
    return record["binary_sha256"]


def jobs(nodes, binary, digest, root, submit):
    require(len(nodes) == 2 and nodes[0] != nodes[1], "two distinct nodes")
    for i, case in enumerate(CASES):
        # Matched and refined force grids exchange nodes across pairs.
        node = nodes[(i+i//2) % 2]
        predecessor = None
        for level in (1, 2):
            key = f"{case}-{level}"
            cmd = ["sbatch", "--parsable", "--nodes=1", "--ntasks=1", "--cpus-per-task=4",
                   "--time=00:25:00", "--mem=8G", f"--job-name=wave-{key}",
                   f"--nodelist={node}", f"--output={root}/{key}-%j.log"]
            if predecessor:
                cmd.extend([f"--dependency=afterok:{predecessor}", "--kill-on-invalid-dep=yes"])
            step = ["srun", "--exact", "--cpu-bind=cores", "--kill-on-bad-exit=1", sys.executable,
                    "-B", str(HERE/"slurm.py"), "run", str(binary), digest, str(root), case, str(level)]
            job = submit(cmd+["--wrap", shlex.join(step)]).strip().split(";", 1)[0]
            require(job.isdecimal() and int(job) > 0, "missing Slurm job ID")
            yield key, job, predecessor
            predecessor = job


def execute(binary, digest, root, case, level):
    require(os.environ.get("SLURM_CPUS_PER_TASK") == "4", "four CPUs per job")
    from run_case import run
    previous = None
    if level == 2:
        first = root/f"{case}-1"
        body = (first/"report.json").read_bytes()
        previous = json.loads(body)
        receipt = json.loads((first/"receipt.json").read_bytes())
        raw = lzma.decompress((first/"trace.xz").read_bytes())
        verify(case, 1, previous, raw, dict(source=SOURCE, binary=digest), body, receipt)
        require(not previous["entropy_decreases"], "failed entropy prerequisite")
    settings = dict(case=case, level=level, source=SOURCE, binary=digest, previous=previous)
    target = root/f"{case}-{level}"
    config = target.with_suffix(".json")
    with config.open("x") as f:
        json.dump(settings, f, allow_nan=False, sort_keys=True)
    run(binary, config, target)
    row = json.loads((target/"report.json").read_bytes())
    require(not row["entropy_decreases"], "entropy decrease")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="action", required=True)
    queue = modes.add_parser("submit", help="use after release and independent control tests pass")
    queue.add_argument("binary", type=Path)
    queue.add_argument("manifest", type=Path)
    queue.add_argument("output", type=Path)
    queue.add_argument("nodes", nargs=2)
    run_one = modes.add_parser("run", help="one allocated Slurm step")
    run_one.add_argument("binary", type=Path)
    run_one.add_argument("digest")
    run_one.add_argument("output", type=Path)
    run_one.add_argument("case", choices=CASES)
    run_one.add_argument("level", type=int, choices=(1, 2))
    args = parser.parse_args()
    root = args.output.resolve()
    if args.action == "submit":
        driver = args.binary.resolve(strict=True)
        digest = release(driver, args.manifest)
        root.mkdir(exist_ok=False)
        with (root/"jobs.tsv").open("x") as book:
            for row in jobs(args.nodes, driver, digest, root, lambda c: subprocess.check_output(c, text=True)):
                print(*row, sep="\t", file=book, flush=True)
    else:
        execute(args.binary, args.digest, root, args.case, args.level)
