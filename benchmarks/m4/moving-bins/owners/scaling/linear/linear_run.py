"""Compare quadratic-only and combined rank-local fits on identical Slurm allocations."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.extend([str(HERE.parent), str(HERE.parent/"fits")])
from fit_run import CASES, gas_trace, order as paired_order
from run import require, science, sha

SOURCE = "7d8078f8246a3dc81154bdf051dcb13de73d7bc9"


def order(case):
    return [s.replace("fits", "linear").replace("window", "fits") for s in paired_order(case)]


def local(tag):
    return tag.startswith("linear") or tag in ("prefix", "restart")


def counts(lines, rank, tag, n):
    offset = 2 if tag == "restart" else 0
    ticks = {"prefix": 2, "restart": 14}.get(tag, 16)
    by_name = {kind: [line.split() for line in lines if line.startswith(kind+" ")]
               for kind in ("FITS", "LINEAR", "PHASE", "MATRIX")}
    for kind, entries in by_name.items():
        expected = 0 if kind == "LINEAR" and not local(tag) else ticks
        require(len(entries) == expected, "missing or extra "+kind)
        for k, row in enumerate(entries, 1):
            require(row[:3] == [kind, str(rank), str(k)], "fit timestamp")
    stored = []
    for k in range(ticks):
        active = int((k+offset+1) % 4 != 0)
        q = by_name["FITS"][k]
        require(len(q) == 5 and int(q[3]) == active, "quadratic scope")
        quadratic = int(q[4])
        linear = n
        if local(tag):
            row = by_name["LINEAR"][k]
            require(len(row) == 5 and int(row[3]) == active, "linear scope")
            linear = int(row[4])
        owned = int(by_name["PHASE"][k][6])
        traces = int(by_name["MATRIX"][k][6])
        require(0 <= owned <= quadratic <= n and 0 <= traces <= quadratic, "quadratic support")
        if not active:
            require(quadratic == linear == n, "synchronized fit fallback")
        else:
            if local(tag):
                # The irregular control uses primitive linear reconstruction.
                # It has no additional average polynomials to count.
                require(max(owned, traces) <= linear <= quadratic, "linear support")
                if n != 64:
                    require(linear <= owned+traces, "linear union")
            stored.append(linear)
    return stored

def main():
    case, *parents = sys.argv[1:]
    side, ranks, workers = CASES[case]
    job = int(os.environ["SLURM_JOB_ID"])
    serial = ranks == 1
    nodes = 1 if serial else 2
    require((ranks, workers, nodes) == tuple(int(os.environ["SLURM_"+key]) for key in
            ("NTASKS", "CPUS_PER_TASK", "JOB_NUM_NODES")), "Slurm layout")
    base = Path.cwd()
    out = base/f"linear-{job}"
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
            args.append("--linear" if local(tag) else "--fits")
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
                counts(lines, rank, tag, side**3)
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
