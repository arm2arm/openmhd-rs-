"""128³ CIC comparison and optional four-step restart. Run under Slurm after check_mpi.py passes."""
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import subprocess
import sys
import time

N = 128**3
SIDE = 256
START, END = 0.015625, 0.0156875
IC = "47bf5ff4615bc96c91deba8f7d54ba794fc0b49187660829ed0c3f8a43969aca"
INITIAL = "618a25421bb060f34b73902ea642f1feb3249a75b8ee2cdcbe295d006ffc88ff"

STEPS = 1
LOCAL = int(os.environ.get("PM_ONE_NODE_RANKS", "0"))
if os.environ.get("PM_RESUME") == "1":
    START, END, STEPS = 0.0156875, 0.016, 4
    IC = INITIAL = "76f7a61c2e8db3971ff05a56f0632b3bdfcbc9da17e8e8d355c2a6925678c735"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fingerprint(path, rows=None):
    h = hashlib.sha256()
    n = 0
    with path.open("rb") as f:
        for buf in iter(lambda: f.read(1 << 20), b""):
            n += buf.count(b"\n")
            h.update(buf)
    require(rows is None or n == rows, f"{path}: wrong row count {n}")
    return h.hexdigest()


def write(path, data):
    with path.open("x") as f:
        json.dump(data, f, allow_nan=False, indent=2)
        f.write("\n")


def task(label, exe, source):
    rank = int(os.environ["SLURM_PROCID"])
    threads = int(os.environ["SLURM_CPUS_PER_TASK"])
    stem = Path(label) / str(rank)
    cmd = [exe, "--threads", str(threads), source, "50", "256", "0.308", "100",
           "43.0187083681447", str(START), "0.005", "epoch.txt", label + "/out"]
    with stem.with_suffix(".log").open("xb") as f:
        t = time.monotonic()
        subprocess.run(cmd, check=True, stdout=f, stderr=subprocess.STDOUT)
        elapsed = time.monotonic() - t
    write(stem.with_suffix(".json"), dict(
        rank=rank, node=int(os.environ["SLURM_NODEID"]), workers=threads,
        elapsed_s=elapsed, max_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss))


def run(label, exe, source):
    require(fingerprint(Path(source)) == IC, "wrong initial conditions")
    require(Path("epoch.txt").read_text().split() == [str(END)], "wrong endpoint")
    path = Path(label)
    path.mkdir()
    ranks = int(os.environ["SLURM_NTASKS"])
    require((label == "serial" and ranks == 1) or (label == "mpi" and ranks >= 2),
            "unsupported layout")
    t = time.monotonic()
    subprocess.run(["srun", "--exact", "--mpi=pmix_v4", "--cpu-bind=cores",
                    "-n", str(ranks), "-c", os.environ["SLURM_CPUS_PER_TASK"],
                    sys.executable, "-B", __file__, "task", label, exe, source], check=True)
    elapsed = time.monotonic() - t
    write(path / "job.json", dict(job=int(os.environ["SLURM_JOB_ID"]),
          nodes=int(os.environ["SLURM_JOB_NUM_NODES"]), ranks=ranks, elapsed_s=elapsed,
          binary_sha256=fingerprint(Path(exe)), input_sha256=IC))


def metrics(label):
    path = Path(label)
    job = json.loads((path / "job.json").read_text())
    ranks = job["ranks"]
    tasks = []
    for rank in range(ranks):
        stem = path / str(rank)
        row = json.loads(stem.with_suffix(".json").read_text())
        require(row["rank"] == rank and row["max_rss_kib"] > 0, "task measurement")
        if label == "mpi":
            log = stem.with_suffix(".log").read_text()
            work = re.findall(r"^pm rank=(\d+) rows=(\d+) steps=(\d+) grid_nodes=(\d+) "
                              r"fft_lines=(\d+) a=(\S+)$", log, re.M)
            done = re.findall(r"^pm-complete rank=(\d+) ranks=(\d+) workers=(\d+) "
                              r"received=(\d+) elapsed_s=(\S+)$", log, re.M)
            require(len(work) == len(done) == 1, "incomplete MPI task")
            r, n, steps, nodes, lines, a = work[0]
            rr, size, workers, received, elapsed = done[0]
            require(rank == int(r) == int(rr) and int(size) == ranks and
                    int(workers) == row["workers"] and int(steps) == STEPS and float(a) == END,
                    "inconsistent timestep or layout")
            row.update(particles=int(n), nodes=int(nodes), fft_lines=int(lines),
                       received_bytes=int(received), solver_s=float(elapsed))
        tasks.append(row)
    require(len({t["node"] for t in tasks}) == job["nodes"], "node count")
    if label == "mpi":
        require(ranks >= 2, "MPI needs multiple ranks")
        if STEPS == 4:
            require(LOCAL in (0, 16, 32, 48) and ranks == (LOCAL or 16) and
                    job["nodes"] == (1 if LOCAL else 2) and
                    all(t["workers"] == 1 for t in tasks), "restart layout")
        for key, value in [("particles", N), ("nodes", SIDE**3), ("fft_lines", 12*SIDE**2)]:
            require(sum(t[key] for t in tasks) == value, key)
    job["tasks"] = tasks
    return job


def compare():
    dirs = [Path(label) / "out" for label in ("serial", "mpi")]
    index = (dirs[0] / "snapshots.csv").read_bytes()
    require(index == (dirs[1] / "snapshots.csv").read_bytes(), "index mismatch")
    rows = list(csv.reader(index.decode().splitlines()))
    require(len(rows) == 3 and rows[0] == ["snapshot", "scale_factor", "redshift", "step"],
            "index format")
    state = []
    for i, a in enumerate((START, END)):
        idx, scale, z, step = rows[1+i]
        require(int(idx) == i and int(step) == i * STEPS and float(scale) == a and float(z) == 1/a - 1,
                f"epoch {i}")
        name = f"particles-{i:04d}.csv"
        left, right = (d / name for d in dirs)
        digest = fingerprint(left, N+1)
        require(fingerprint(right, N+1) == digest, f"snapshot {i} digest")
        with left.open("rb") as s, right.open("rb") as p:
            while True:
                buf = s.read(1 << 20)
                require(buf == p.read(1 << 20), f"snapshot {i} bytes")
                if not buf:
                    break
        state.append(dict(a=a, step=i * STEPS, particles=N, bytes=left.stat().st_size, sha256=digest))
    require(state[0]["sha256"] == INITIAL and state[1]["sha256"] != INITIAL,
            "initial state or motion")
    if LOCAL:
        require(STEPS == 4 and state[-1]["sha256"] ==
                "02743dbfcb598acbab938e8c6a2309e49b62036fe7912eba488e5ca5fe762014",
                "restart endpoint changed")
    write(Path("result.json"), dict(
        verifier_sha256=fingerprint(Path(__file__)), index_sha256=hashlib.sha256(index).hexdigest(),
        snapshots=state, serial=metrics("serial"), mpi=metrics("mpi")))
    print("Both snapshots and the index are byte-identical. All work totals match.")


if __name__ == "__main__":
    if sys.argv[1:] == ["compare"]:
        compare()
    elif sys.argv[1] in ("task", "run"):
        (run if sys.argv[1] == "run" else task)(*sys.argv[2:])
    else:
        sys.exit("expected run {mpi|serial} EXECUTABLE INPUT or compare")
