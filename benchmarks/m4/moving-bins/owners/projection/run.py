"""Compare the distributed induction solve against replicated correction."""
from concurrent.futures import ThreadPoolExecutor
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
    args = sys.argv[1:]
    parallel = args[-1:] == ['--parallel']
    problem, mode, small, large = args[:-1] if parallel else args
    small, large = int(small), int(large)
    if problem not in ("wave", "gas", "irregular") or mode not in ("mixed", "deep", "switch"):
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
    schedule = [("serial", 1, "new", "end", "forced"),
                ("prefix", small, "new", "pending", "projection"),
                ("restart", large, "prefix", "end", "projection"),
                ("forced", large, "new", "end", "projection-force"),
                ("baseline", large, "new", "end", "stencil"),
                ("direct", large, "new", "end", "projection")]
    report["parallel"] = parallel
    if parallel:
        if int(os.environ["SLURM_NTASKS"]) < 4*large+2:
            raise ValueError("insufficient cores for concurrent Slurm steps")
        launch += ["--exclusive", "--mem=6G"]

    def execute(entry):
        tag, count, source, stop, policy = entry
        nodes = min(2, count)
        args = [f"--nodes={nodes}", f"--ntasks={count}",
                f"--ntasks-per-node={count // nodes}",
                f"--error={tag}-%t.log", f"--output={tag}-%t.txt",
                sys.executable, "-B", str(base / "affinity.py"), str(driver),
                "serial" if tag == "serial" else "1", problem, mode, source, stop, tag, policy]
        start = time.monotonic()
        subprocess.run(launch + args, check=True, cwd=out, timeout=900)
        seconds = time.monotonic() - start
        digest = sha(out / tag)
        print(tag, count, seconds, digest, flush=True)
        return dict(ranks=count, policy=policy, checkpoint=digest, seconds=seconds)

    if parallel:
        # Keep prefix and restart in one sequential lane. Each other
        # integration has distinct files and a disjoint Slurm step.
        with ThreadPoolExecutor(max_workers=5) as pool:
            jobs = {e[0]: pool.submit(execute, e) for e in schedule if e[0] != "restart"}
            jobs["prefix"].result()
            jobs["restart"] = pool.submit(execute, schedule[2])
            report["segments"] = {k: f.result() for k, f in jobs.items()}
    else:
        for entry in schedule:
            report["segments"][entry[0]] = execute(entry)

    lines = (out / "serial-0.txt").read_text().splitlines()
    for tag, count, source, stop, policy in schedule:
        digest = report["segments"][tag]["checkpoint"]
        if digest != lines[1 if tag == "prefix" else -1].split()[-1]:
            raise ValueError(f"{tag} checkpoint differs from serial")
        if stop == "end" and (out / tag).read_bytes() != (out / "serial").read_bytes():
            raise ValueError(f"{tag} final bytes differ")
        for rank in range(count):
            log = (out / f"{tag}-{rank}.txt").read_text().splitlines()
            offset = 2 if tag == "restart" else 0
            if offset:
                if not log or not log.pop(0).startswith(f"RESUME {rank} "):
                    raise ValueError(f"{tag} missing restart")
            expected = lines[offset:2 if tag == "prefix" else None]
            if [r.split()[8:] for r in log] != [r.split()[8:] for r in expected]:
                raise ValueError(f"{tag} rank {rank} diverged from the serial trace")
    (out / "run.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
