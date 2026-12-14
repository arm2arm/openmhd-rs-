"""Run one resolution and layout inside an exclusive set of bound Slurm CPUs."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time

# (ranks, Rayon workers per rank). Every MPI job spans two nodes.
LAYOUTS = {8: [(2, 1), (2, 2), (4, 1)],
           16: [(2, 1), (2, 2), (2, 4), (2, 8), (2, 16), (4, 4), (4, 8), (8, 2), (16, 1)]}
TRIALS = 3


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def science(folder, tag, rank, side):
    stem = folder / f"{tag}-{rank}"
    ticks = [row.split() for row in stem.with_suffix(".txt").read_text().splitlines()]
    require(len(ticks) == 16, "incomplete trajectory")
    for k, row in enumerate(ticks, 1):
        require(len(row) == 20 and row[:3] == ["TICK", str(rank), str(k)]
                and float(row[8]) == k/8192 and int(row[12]) <= 3*side**3
                and all(0 < float(v) < math.inf for v in row[14:16])
                and 0 <= float(row[16]) <= 1e-12 and 0 <= float(row[17]) <= 1e-10
                and 0 <= float(row[18]) <= 1e-9 and re.fullmatch("[a-f0-9]{64}", row[19]),
                "invalid clock, checkpoint or physical result")
    lines = stem.with_suffix(".log").read_text().splitlines()
    div = [s.split() for s in lines if s.startswith("DIVB ")]
    require(len(div) == 4, "incomplete divergence trace")
    for k, d in enumerate(div, 1):
        require(len(d) == 15 and d[1:3] == [str(rank), str(4*k)] and float(d[3]) == k/2048
                and int(d[4]) == side**3 and all(math.isfinite(float(x)) for x in d[5:14])
                and re.fullmatch("[0-9a-f]{64}", d[-1]), "divergence trace")
    return [t[8:] for t in ticks], [d[2:] for d in div]


def main():
    path = Path.cwd()
    side = int(sys.argv[1])
    job, ranks, workers = (int(os.environ["SLURM_"+key]) for key in
                           ("JOB_ID", "NTASKS", "CPUS_PER_TASK"))
    serial = ranks == 1
    nodes = 1 if serial else 2
    require(side in LAYOUTS and int(os.environ["SLURM_JOB_NUM_NODES"]) == nodes
            and (workers == 1 if serial else (ranks, workers) in LAYOUTS[side]), "wrong Slurm layout")
    out = path/f"scale-{job}"
    out.mkdir()
    report = dict(job=job, side=side, source=(path/"revision").read_text().strip(),
                  binary=sha(path/"driver"), runner=sha(Path(__file__)), affinity=sha(path/"affinity.py"),
                  toolchain=(path/"toolchain").read_text().splitlines(), runs={})
    if not serial:
        ref = Path(sys.argv[2]).resolve()
        proof = json.loads((ref/"run.json").read_bytes())
        require(list(proof["runs"]) == ["serial"] and all(proof[k] == report[k] for k in
                ("side", "source", "binary", "affinity", "runner", "toolchain")), "wrong reference")
        report["reference"] = proof["job"]
        expected = science(ref, "serial", 0, side)
        require(proof["runs"]["serial"]["checkpoint"] == expected[0][-1][-1] == sha(ref/"serial"),
                "changed serial checkpoint")
    for i in range(1 if serial else TRIALS):
        tag = "serial" if serial else f"trial{i}"
        policy = "forced" if serial else "assembly"
        args = ["srun", "--exact", "--mpi=pmix_v4", "--cpu-bind=cores", "--kill-on-bad-exit=1",
                f"--cpus-per-task={workers}", f"--nodes={nodes}", f"--ntasks={ranks}",
                f"--ntasks-per-node={ranks//nodes}", f"--error={tag}-%t.log", f"--output={tag}-%t.txt",
                sys.executable, "-B", str(path/"affinity.py"), str(path/"driver"),
                "serial" if serial else str(workers), "--scaling"]
        if not serial:
            args.append("--window")
        args += ["wave", "switch", "new", "end", tag, policy]
        if side == 16:
            args.append("16")
        start = time.monotonic()
        subprocess.run(args, check=True, timeout=600, cwd=out)
        seconds = time.monotonic()-start
        checkpoint = sha(out/tag)
        if serial:
            expected = science(out, tag, 0, side)
        else:
            require((out/tag).read_bytes() == (ref/"serial").read_bytes(), "native file differs")
        require(checkpoint == expected[0][-1][-1], "on-disk digest differs")
        pins = set()
        for rank in range(ranks):
            require(science(out, tag, rank, side) == expected, f"serial mismatch on rank {rank}")
            lines = (out/f"{tag}-{rank}.log").read_text().splitlines()
            binding, = [json.loads(v[8:]) for v in lines if v.startswith("binding ")]
            mask = {(binding["node"], cpu) for cpu in binding["cpus"]}
            require(len(mask) == workers and not pins & mask, "overlapping rank affinity")
            pins.update(mask)
            phases = [line.split() for line in lines if line.startswith("PHASE ")]
            require(len(phases) == (0 if serial else 16) and all(int(row[3]) == workers
                    for row in phases), "inactive or incomplete team")
        require(len({node for node, cpu in pins}) == nodes, "node count")
        report["runs"][tag] = dict(ranks=ranks, threads=workers, policy=policy,
                                   clipped=not serial, opening=not serial,
                                   seconds=seconds, checkpoint=checkpoint)
        print(tag, side, ranks, workers, seconds, checkpoint, flush=True)
    (out/"run.json").write_text(json.dumps(report, allow_nan=False, indent=2)+"\n")


if __name__ == "__main__":
    main()
