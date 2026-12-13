"""Cross-layout restarts with a nonempty conservative ledger and adaptive geometry."""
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


def check():
    folder = out/"adaptive"
    folder.mkdir()
    def serial(stop):
        cmd = launch + ["--nodes=1", "--ntasks=1", "--ntasks-per-node=1", "--cpus-per-task=1",
                        exe, "serial", "new", stop, "reference-"+stop]
        start = time.monotonic()
        subprocess.run(cmd, check=True, cwd=folder, timeout=900)
        print("serial", stop, time.monotonic()-start, flush=True)
    serial("end")
    serial("pending")

    def parallel(ranks, source, stop, tag, expected_edits):
        threads = 96//ranks
        cmd = launch + ["--nodes=2", f"--ntasks={ranks}", f"--ntasks-per-node={ranks//2}",
                        f"--cpus-per-task={threads}", f"--error={tag}-%t.log", f"--output={tag}-%t.txt",
                        "python3", "-B", str(base/"affinity.py"), exe, str(threads),
                        source, stop, tag]
        start = time.monotonic()
        subprocess.run(cmd, cwd=folder, timeout=900, check=True)
        wall = time.monotonic()-start
        require((folder/tag).read_bytes() == (folder/("reference-"+stop)).read_bytes(), "checkpoint mismatch")
        masks = {}
        work = []
        traffic = []
        common = set()
        for rank in range(ranks):
            row = (folder/f"{tag}-{rank}.txt").read_text().split()
            require(len(row) == 12 and row[0] == "ADAPT", "rank report")
            i, world, steps, count, rx, pending = map(int, row[1:7])
            p, gcl, budget = map(float, row[7:10])
            require(i == rank and world == ranks and count > 0 and rx > 0, "missing rank work")
            require((pending > 0) == (stop == "pending") and p > 0 and gcl <= 1e-12
                    and budget <= 1e-10, "stage gate")
            common.add((steps, pending, p, gcl, budget, int(row[10]), int(row[11])))
            work.append(count)
            traffic.append(rx)
            lines = (folder/f"{tag}-{rank}.log").read_text().splitlines()
            binding, = [json.loads(v[8:]) for v in lines if v.startswith("binding ")]
            mask = set(binding["cpus"])
            old = masks.setdefault(binding["node"], set())
            require(len(mask) == threads and mask.isdisjoint(old), "overlapping thread teams")
            old.update(mask)
        require(len(masks) == 2 and all(len(v) == 48 for v in masks.values()), "two full nodes")
        require(len(common) == 1, "rank agreement")
        events, pending, pressure, gcl, budget, faces, edits = common.pop()
        require(sum(work) == faces and edits == expected_edits, "face and edit accounting")
        require(max(work)-min(work) <= events, "unbalanced face counts")
        print(tag, ranks, events, pending, wall, flush=True)
        return dict(ranks=ranks, threads=threads, events=events, pending=pending, seconds=wall,
                    work=sum(work), work_range=[min(work), max(work)], received=sum(traffic),
                    pressure=pressure, gcl=gcl, budget=budget, edits=edits,
                    same_as_serial=True, checkpoint=sha(folder/tag))

    r = dict(prefix=parallel(4, "new", "pending", "prefix", 1),
             restart=parallel(48, "prefix", "end", "restart", 3),
             direct=parallel(48, "new", "end", "direct", 4))
    for k in ("work","events","edits"):
        require(r["prefix"][k]+r["restart"][k] == r["direct"][k], "inconsistent segments")
    return r


summary = dict(revision=Path(key+"-revision").read_text().strip(),
               toolchain=(out/"toolchain").read_text().splitlines(),
               hashes={x:sha(base/x) for x in [key+".sh", key+"-source.tar.gz",
                                               "adapt-parallel.py", "affinity.py"]},
               binary=sha(out/"driver"), cases=[])
summary["cases"].append(check())
(out/"summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False)+"\n")
