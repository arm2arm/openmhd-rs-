"""Run one 200 Myr REANA case using the existing MPI galaxy executable."""

import hashlib
import json
import lzma
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from measure import measure
from mpi_runtime import environment

BINARY = "5a629b1b60dc5ce1f43e131530144c5c4703f677772f7cceaf36082f78559901"
SOURCE = "4d300313b949b54fffd1179b6463be5f12beebd7"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(case):
    if case not in ("control", "wind"):
        raise ValueError("use control or wind")
    out = Path("outputs")
    out.mkdir()
    program = Path("galaxy-mpi").resolve()
    program.write_bytes(lzma.decompress(Path("galaxy-mpi.xz").read_bytes()))
    if sha(program) != BINARY:
        raise ValueError("binary mismatch")
    program.chmod(0o755)
    env = environment("mpi", dict(os.environ, RAYON_NUM_THREADS="4", OMP_NUM_THREADS="1",
                                  MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1"))
    meta = dict(case=case, binary=BINARY, source=SOURCE, ranks=2, threads_per_rank=4,
                visible_cpus=os.cpu_count(), affinity=len(os.sched_getaffinity(0)),
                scripts={s: sha(s) for s in ("run.py", "measure.py", "mpi_runtime.py")},
                began=time.time(), complete=False)
    for k in ("cpu.max", "memory.max"):
        p = Path("/sys/fs/cgroup") / k
        if p.exists():
            meta[k] = p.read_text().strip()

    def save():
        (out / "run.json").write_text(json.dumps(meta, indent=2) + "\n")

    save()
    previous = {}
    flags = ["--sfr"]
    if case == "wind":
        flags += ["--wind-fraction", "0.25", "--wind-loading", "2"]
    for myr in range(0, 201, 5):
        command = ["mpiexec", "-launcher", "fork", "-bind-to", "none", "-n", "2",
                   str(program), "alone", "1", f"{myr / 1000:.3f}", "3", "outputs",
                   "0", "1", *flags]
        with (out / "solver.log").open("ab") as log:
            proc = subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT,
                                  timeout=3600)
        if proc.returncode:
            print((out / "solver.log").read_text()[-2000:], flush=True)
            raise SystemExit(proc.returncode)
        state = out / "restart.bin"
        if myr % 50 == 0:
            shutil.copyfile(state, out / f"state-{myr:03}.bin")
        row, previous = measure(state, myr, case == "wind", previous)
        with (out / "flow.jsonl").open("a") as log:
            print(json.dumps(row, allow_nan=False), file=log)
        meta.update(myr=myr, steps=row["steps"], latest=time.time())
        save()
        print(case, myr, row["steps"], row.get("wind", {}).get("events", 0), flush=True)
    meta.update(complete=True, hashes={s: sha(out / s) for s in
                ("flow.jsonl", "feedback.tsv", "history.tsv", "solver.log", "restart.bin")})
    save()


if __name__ == "__main__":
    run(sys.argv[1])
