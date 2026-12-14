"""Run one two-node moving-ledger case under Slurm. See README.md."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    problem, mode, small, large = sys.argv[1:]
    small, large = int(small), int(large)
    if problem not in ("wave", "gas", "irregular") or mode not in ("mixed", "deep"):
        raise ValueError("invalid case")
    if small % 2 or large % 2 or not 2 <= small < large:
        raise ValueError("need two different even rank counts")
    base = Path.cwd()
    out = base / ("case-" + os.environ["SLURM_JOB_ID"])
    out.mkdir()
    launch = ["srun", "--exact", "--mpi=pmix_v4", "--cpu-bind=cores",
              "--kill-on-bad-exit=1", "--cpus-per-task=1"]
    driver = base / "driver"
    report = dict(problem=problem, mode=mode, job=int(os.environ["SLURM_JOB_ID"]),
                  source=(base / "revision").read_text().strip(),
                  toolchain=(base / "toolchain").read_text().splitlines(),
                  binary=sha(driver), runner=sha(Path(__file__)), segments={})
    for tag, count, source, stop in (("serial", 1, "new", "end"),
                                     ("prefix", small, "new", "pending"),
                                     ("restart", large, "prefix", "end"),
                                     ("direct", large, "new", "end")):
        nodes = min(2, count)
        args = [f"--nodes={nodes}", f"--ntasks={count}",
                f"--ntasks-per-node={count // nodes}",
                f"--error={tag}-%t.log", f"--output={tag}-%t.txt",
                sys.executable, "-B", str(base / "affinity.py"), str(driver),
                "serial" if tag == "serial" else "1", problem, mode, source, stop, tag]
        start = time.monotonic()
        subprocess.run(launch + args, check=True, cwd=out, timeout=900)
        seconds = time.monotonic() - start
        digest = sha(out / tag)
        lines = (out / "serial-0.txt").read_text().splitlines()
        if digest != lines[1 if tag == "prefix" else -1].split()[-1]:
            raise ValueError(f"{tag} checkpoint differs from serial")
        if stop == "end" and (out / tag).read_bytes() != (out / "serial").read_bytes():
            raise ValueError(f"{tag} final bytes differ")
        report["segments"][tag] = dict(ranks=count, checkpoint=digest, seconds=seconds)
        print(tag, count, seconds, digest, flush=True)
    (out / "run.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
