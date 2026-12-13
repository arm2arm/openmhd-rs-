"""Cross-layout restarts of a single, fully coupled, replicated 3D MHD state."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

base = Path.cwd()
job = os.environ["SLURM_JOB_ID"]
out = base / ("face-" + job)
out.mkdir()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(value, message):
    if not value:
        raise ValueError(message)


def command(args, folder):
    start = time.monotonic()
    proc = subprocess.run(args, cwd=folder, stdout=subprocess.PIPE, timeout=180, check=True)
    return proc.stdout, time.monotonic() - start


def run(problem, motion):
    case = problem + "-" + motion
    folder = out / case
    folder.mkdir()
    blast = problem == "blast"
    fixture = "periodic-blast-v1" if blast else "periodic-orszag-tang-v1"
    end = 1 / (8192 if blast else 512)
    control = [str(base / "face-reference"), "--projected-initial-v1", "--cartesian-drift-hlld-v1"]
    cmd = ["srun", "--exact", "--mpi=pmix_v4", "--cpu-bind=cores", "--kill-on-bad-exit=1"]

    def serial(count):
        args = ["segment", fixture, "8", "1", motion, str(end), "4", str(count), "s" + str(count)]
        data, _ = command(cmd + ["--nodes=1", "--ntasks=1", "--ntasks-per-node=1", "--cpus-per-task=1", *control, *args], folder)
        return hashlib.sha256(data).hexdigest()

    serial(1)
    serial(2)
    trace = serial(4)

    def advance(ranks, first, last, source, tag):
        threads = 96 // ranks
        args = ["--nodes=2", f"--ntasks={ranks}", f"--ntasks-per-node={ranks//2}",
                f"--cpus-per-task={threads}", f"--error={tag}-%t.log", f"--output={tag}-%t.txt",
                "python3", "-B", str(base/"affinity.py"), str(base/"face-mpi"),
                str(threads), problem, motion, source, str(last-first), tag]
        _, wall = command(cmd + args, folder)
        require((folder/tag).read_bytes() == (folder/f"s{last}").read_bytes(), "checkpoint bytes")
        cpus = {"nnew001": set(), "nnew002": set()}
        records = []
        for rank in range(ranks):
            line = (folder/f"{tag}-{rank}.txt").read_text().split()
            require(len(line) == 12 and line[0] == "DRIFT", "rank report")
            a,b,c,d,work,rx = map(int,line[1:7])
            exchange,elapsed,pressure,residual = map(float,line[7:11])
            calls = int(line[11])
            require((a,b,c,d)==(rank,ranks,first,last) and work>0 and rx>0, "rank work")
            require(pressure>0 and 0<=residual<=1e-9 and 0<=exchange<=elapsed, "stage diagnostics")
            lines = (folder/f"{tag}-{rank}.log").read_text().splitlines()
            binding, = [json.loads(v[8:]) for v in lines if v.startswith("binding ")]
            mask = set(binding["cpus"])
            old = cpus[binding["node"]]
            require(len(mask)==threads and old.isdisjoint(mask),"affinity")
            old.update(mask)
            records.append(dict(work=work, received=rx, binding=binding, calls=calls,
                                exchange=exchange, elapsed=elapsed, pressure=pressure, residual=residual))
        require(all(len(v)==48 for v in cpus.values()), "two nodes")
        require(sum(r["work"] for r in records)==2*1536*(last-first),"two complete sweeps per step")
        require(len({(r["pressure"],r["residual"],r["calls"]) for r in records})==1,"rank agreement")
        require(3072*(last-first)<=records[0]["calls"]<=6144*(last-first), "solve count")
        print(case, tag, ranks, wall, flush=True)
        return dict(first=first,last=last,world=ranks,threads=threads,input=sha(folder/source),
                    checkpoint=sha(folder/tag),wall=wall,ranks=records)

    return dict(problem=problem, motion=motion, end=end, trace=trace,
                serial={i:sha(folder/f"s{i}") for i in [1,2,4]},
                direct=advance(96,1,4,"s1","direct"),
                start=advance(96,1,2,"s1","start"),
                resume=advance(8,2,4,"start","resume"))


summary = dict(job=job, revision=Path("face-revision").read_text().strip(),
               build_env=Path("face-toolchain.txt").read_text().splitlines(),
               files={name:sha(base/name) for name in [
                   "face-reference","face-mpi","face-build.sh","face-check.sh","face-check.py","affinity.py"]},
               cases=[])
require(sha(base/"face-mpi")==sha(base/"face-reference"), "executable identity")
for problem in ("vortex","blast"):
    for motion in ("fixed","rigid-rest"):
        summary["cases"].append(run(problem,motion))
        (out/"result.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
