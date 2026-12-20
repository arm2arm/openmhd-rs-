"""Run one assigned Slurm comparison and record logical work, placement and resource use."""
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time

def worker(cmd):
    # The wrapper runs exactly one executable. ru_maxrss is KiB on Linux.
    print("BIND", os.environ["SLURM_NODEID"], *sorted(os.sched_getaffinity(0)), file=sys.stderr, flush=True)
    subprocess.run(cmd, check=True, close_fds=False)
    print("PEAK", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss, file=sys.stderr)

def start(executable, args):
    ranks, nodes, threads = (int(os.environ[k]) for k in
                             ("SLURM_NTASKS","SLURM_NNODES","SLURM_CPUS_PER_TASK"))
    job = int(os.environ["SLURM_JOB_ID"])
    path = Path(executable).resolve()
    root = Path(f"run-{job}")
    root.mkdir()
    cmd = ["srun","--exact","--mpi=pmix_v4","--cpu-bind=cores","--kill-on-bad-exit=1",
           f"--nodes={nodes}",f"--ntasks={ranks}",f"--cpus-per-task={threads}",
           "--error=rank-%t.log",sys.executable,"-B",str(Path(__file__).resolve()),
           "worker",str(path),*args]
    begin = time.monotonic()
    with (root/"stdout").open("xb") as f:
        subprocess.run(cmd, cwd=root, stdout=f, check=True)
    wall = time.monotonic()-begin
    records = [(root/f"rank-{i}.log").read_text().splitlines() for i in range(ranks)]
    allowed = ("BIND ", "PEAK ", "tree ", "slab ", "iteration ", "runtime ", "setup ")
    if not all(s.startswith(allowed) for rows in records for s in rows):
        raise ValueError("unexpected rank log")
    # All requested iterations must be byte-identical across methods.
    fields = sorted(root.glob("field*.bin"))
    hashes = [sha256(f.read_bytes()).hexdigest() for f in fields]
    if path.name == "treepm-mpi":
        count = int(args[3]) if len(args)==4 else 1
        if len(fields)!=count or len(set(hashes))!=1 or any(f.stat().st_size!=56*int(args[0])**3 for f in fields):
            raise ValueError("inconsistent force field, iteration count or size")
    elif fields or path.name!="pm-slabs":
        raise ValueError("unexpected executable or output")
    row = dict(job=job, exe=path.name, digest=sha256(path.read_bytes()).hexdigest(),
               args=args, ranks=ranks, nodes=nodes, threads=threads, wall=wall,
               records=records, fields=hashes, stdout=(root/"stdout").read_text().splitlines())
    data = (json.dumps(row, separators=(",",":"), sort_keys=True,allow_nan=False)+"\n").encode()
    (root/"record.json").write_bytes(data)
    print(sha256(data).hexdigest(),f" {root}/record.json")
    print("WALL",wall,"FIELD",hashes[:1])

if __name__=="__main__":
    if sys.argv[1]=="worker":
        worker(sys.argv[2:])
    else:
        start(sys.argv[1], sys.argv[2:])
