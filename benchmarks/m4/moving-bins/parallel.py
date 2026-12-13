"""Cross-layout restarts with a nonempty conservative ledger and moving geometry."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

base = Path.cwd()
key = sys.argv[1]
out = Path(sys.argv[2]).absolute()
exe = str(out/"driver")
launch = ["srun", "--exact", "--mpi=pmix_v4", "--cpu-bind=cores", "--kill-on-bad-exit=1"]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check(problem, mode):
    folder = out/(problem+"-"+mode)
    folder.mkdir()
    def serial(stop):
        cmd = launch + ["--nodes=1", "--ntasks=1", "--ntasks-per-node=1", "--cpus-per-task=1",
                        exe, "serial", problem, mode, "new", stop, "reference-"+stop]
        subprocess.run(cmd, check=True, cwd=folder, timeout=180)
    serial("end")
    if mode == "mixed":
        serial("pending")

    def parallel(ranks, source, stop, tag, sweeps):
        threads = 96//ranks
        cmd = launch + ["--nodes=2", f"--ntasks={ranks}", f"--ntasks-per-node={ranks//2}",
                        f"--cpus-per-task={threads}", f"--error={tag}-%t.log", f"--output={tag}-%t.txt",
                        "python3", "-B", str(base/"affinity.py"), exe, str(threads),
                        problem, mode, source, stop, tag]
        start = time.monotonic()
        subprocess.run(cmd, cwd=folder, timeout=240, check=True)
        wall = time.monotonic()-start
        require((folder/tag).read_bytes() == (folder/("reference-"+stop)).read_bytes(), "checkpoint mismatch")
        masks = {}
        work = []
        traffic = []
        common = set()
        for rank in range(ranks):
            row = (folder/f"{tag}-{rank}.txt").read_text().split()
            require(len(row) == 11 and row[0] == "MOVING", "rank report")
            i, world, steps, count, rx, pending = map(int, row[1:7])
            p, gcl, budget = map(float, row[7:10])
            require(i == rank and world == ranks and count > 0 and rx > 0, "missing rank work")
            require((pending > 0) == (stop == "pending") and p > 0 and gcl <= 1e-12
                    and budget <= 1e-10, "stage gate")
            common.add((steps, pending, p, gcl, budget, int(row[10])))
            work.append(count)
            traffic.append(rx)
            lines = (folder/f"{tag}-{rank}.log").read_text().splitlines()
            binding, = [json.loads(v[8:]) for v in lines if v.startswith("binding ")]
            mask = set(binding["cpus"])
            old = masks.setdefault(binding["node"], set())
            require(len(mask) == threads and mask.isdisjoint(old), "overlapping thread teams")
            old.update(mask)
        require(len(masks) == 2 and all(len(v) == 48 for v in masks.values()), "two full nodes")
        require(len(common) == 1 and sum(work) == 1536*sweeps, "rank agreement and exact face count")
        events, pending, pressure, gcl, budget, solves = common.pop()
        print(problem, mode, tag, ranks, events, pending, wall, flush=True)
        return dict(ranks=ranks, threads=threads, events=events, pending=pending, seconds=wall,
                    work=sum(work), work_range=[min(work), max(work)], received=sum(traffic),
                    pressure=pressure, gcl=gcl, budget=budget, solves=solves,
                    same_as_serial=True, checkpoint=sha(folder/tag))

    r = dict(problem=problem, mode=mode)
    if mode == "mixed":
        r["prefix"] = parallel(4, "new", "pending", "prefix", 2)
        r["restart"] = parallel(96, "prefix", "end", "restart", 6)
        r["direct"] = parallel(96, "new", "end", "direct", 8)
    else:
        r["direct"] = parallel(96, "new", "end", "direct", 4)
    return r


summary = dict(revision=Path(key+"-revision").read_text().strip(),
               toolchain=(out/"toolchain").read_text().splitlines(),
               hashes={x:sha(base/x) for x in [key+".sh", key+"-source.tar.gz",
                                               "move-parallel.py", "affinity.py"]},
               binary=sha(out/"driver"), cases=[])
for fixture in ("wave", "gas"):
    for policy in ("equal", "mixed"):
        summary["cases"].append(check(fixture, policy))
        (out/"summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False)+"\n")
