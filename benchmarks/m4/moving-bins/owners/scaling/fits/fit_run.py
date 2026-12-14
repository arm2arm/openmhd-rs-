"""Run one Slurm allocation, comparing --fits and --window on the same cores."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

from run import require, science, sha

SOURCE = "0b1a472c02d4fe2444c818f762f4781ffb493d7c"
# side, MPI ranks (one for serial), workers per rank
CASES = {"s8": (8, 1, 1), "s16": (16, 1, 1), "gas": (4, 1, 1),
         "small": (8, 4, 2), "irregular": (4, 4, 2), "prefix": (4, 2, 1),
         "restart": (4, 4, 2), **{f"r{r}": (16, r, 16//r) for r in (2, 4, 8, 16)}}


def order(case):
    side, ranks, _ = CASES[case]
    if ranks == 1:
        return ["serial"]
    if case in ("prefix", "restart"):
        return [case]
    if side != 16:
        return ["window", "fits"]
    # Alternate which mode launches first, including across layouts.
    sequence = []
    for trial in range(3):
        pair = [f"window{trial}", f"fits{trial}"]
        sequence.extend(pair if (trial+ranks.bit_length()) % 2 else reversed(pair))
    return sequence


def fitted(tag):
    return tag.startswith("fits") or tag in ("prefix", "restart")


def gas_trace(folder, tag, rank):
    lines = (folder/f"{tag}-{rank}.txt").read_text().splitlines()
    if tag == "restart":
        require(lines.pop(0).startswith(f"RESUME {rank} "), "missing restart")
    start = 2 if tag == "restart" else 0
    require(len(lines) == {"prefix": 2, "restart": 14}.get(tag, 16), "trajectory length")
    result = []
    for k, line in enumerate(lines, 1):
        row = line.split()
        require(len(row) == 20 and row[:3] == ["TICK", str(rank), str(k)]
                and float(row[8]) == (start+k)*2.**-23
                and all(0 < float(v) < math.inf for v in row[14:16])
                and 0 <= float(row[16]) <= 1e-12 and 0 <= float(row[17]) <= 1e-10
                and 0 <= float(row[18]) <= 1e-9, "gas clock or physical limit")
        result.append(row[8:])
    return result


def census(lines, rank, tag, n):
    offset = 2 if tag == "restart" else 0
    length = {"prefix": 2, "restart": 14}.get(tag, 16)
    records = [s.split() for s in lines if s.startswith("FITS ")]
    require(len(records) == length, "incomplete fit census")
    sizes = []
    for k, row in enumerate(records, 1):
        active = fitted(tag) and (k+offset) % 4 != 0
        require(len(row) == 5 and row[:4] == ["FITS", str(rank), str(k), str(int(active))],
                "fit mode or timestamp")
        size = int(row[4])
        require(0 <= size <= n and (active or size == n), "fit count")
        sizes.append(size)
    return sizes


def main():
    case, *parents = sys.argv[1:]
    side, ranks, workers = CASES[case]
    job = int(os.environ["SLURM_JOB_ID"])
    serial = ranks == 1
    nodes = 1 if serial else 2
    require((ranks, workers, nodes) == tuple(int(os.environ["SLURM_"+key]) for key in
            ("NTASKS", "CPUS_PER_TASK", "JOB_NUM_NODES")), "Slurm layout")
    base = Path.cwd()
    out = base/f"fit-{job}"
    out.mkdir()
    report = dict(job=job, case=case, side=side, source=(base/"revision").read_text().strip(),
                  binary=sha(base/"driver"), toolchain=(base/"toolchain").read_text().splitlines(),
                  runner=sha(Path(__file__)), affinity=sha(base/"affinity.py"), runs={})
    require(report["source"] == SOURCE, "unexpected solver")
    wave = side != 4

    def trace(folder, name, rank):
        if wave:
            return science(folder, name, rank, side)
        return gas_trace(folder, name, rank)

    def reference(key, tag):
        path = Path(parents.pop(0)).resolve()
        proof = json.loads((path/"run.json").read_bytes())
        require(all(proof[k] == report[k] for k in ("side", "binary", "source", "runner",
                "affinity", "toolchain")) and proof["case"] == key and
                proof["runs"][tag]["checkpoint"] == sha(path/tag), "reference mismatch")
        report[tag] = proof["job"]
        return path

    seed = "new"
    if not serial:
        folder = reference(f"s{side}" if wave else "gas", "serial")
        expected = trace(folder, "serial", 0)
        if case == "prefix":
            expected = expected[:2]
        elif case == "restart":
            seed = str(reference("prefix", "prefix")/"prefix")
            expected = expected[2:]
    require(not parents, "unexpected input")

    for tag in order(case):
        args = ["srun", "--exact", "--mpi=pmix_v4", "--cpu-bind=cores", "--kill-on-bad-exit=1",
                f"--cpus-per-task={workers}", f"--nodes={nodes}", f"--ntasks={ranks}",
                f"--ntasks-per-node={ranks//nodes}", f"--error={tag}-%t.log", f"--output={tag}-%t.txt",
                sys.executable, "-B", str(base/"affinity.py"), str(base/"driver"),
                "serial" if serial else str(workers)]
        if wave:
            args.append("--scaling")
        if not serial:
            args.append("--fits" if fitted(tag) else "--window")
        args += ["wave" if wave else "irregular", "switch" if wave else "mixed", seed,
                 "pending" if tag == "prefix" else "end", tag, "forced" if serial else "assembly"]
        if side == 16:
            args.append("16")
        start = time.monotonic()
        subprocess.run(args, cwd=out, check=True, timeout=900)
        seconds = time.monotonic()-start
        checkpoint = sha(out/tag)
        if serial:
            expected = trace(out, tag, 0)
        elif tag != "prefix":
            require((folder/"serial").read_bytes() == (out/tag).read_bytes(), "native image")
        require(checkpoint == (expected[0] if wave else expected)[-1][-1], "on-disk digest")
        pins = set()
        for rank in range(ranks):
            require(trace(out, tag, rank) == expected, "different serial trace")
            lines = (out/f"{tag}-{rank}.log").read_text().splitlines()
            if not serial:
                census(lines, rank, tag, side**3)
            binding, = [json.loads(v[8:]) for v in lines if v.startswith("binding ")]
            mask = {(binding["node"], cpu) for cpu in binding["cpus"]}
            require(len(mask) == workers and not mask & pins, "overlapping workers")
            pins.update(mask)
        require(len({node for node, cpu in pins}) == nodes, "node assignment")
        report["runs"][tag] = dict(ranks=ranks, threads=workers, policy="forced" if serial else "assembly",
                                   clipped=not serial, opening=not serial, seconds=seconds,
                                   checkpoint=checkpoint)
        print(tag, seconds, checkpoint, flush=True)
    (out/"run.json").write_text(json.dumps(report, allow_nan=False, indent=2)+"\n")


if __name__ == "__main__":
    main()
