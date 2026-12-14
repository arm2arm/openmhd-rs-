"""Compare shared and subscribed potential predictors on identical Slurm allocations."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.extend([str(HERE.parent), str(HERE.parent/"fits"), str(HERE.parent/"linear")])
from fit_run import CASES, gas_trace, order as paired_order
from run import require, science, sha
from linear_run import counts
from verify import payload

SOURCE = "68c99279c2eea5dc38b988904be72df2f4f527ff"


def order(case):
    return [s.replace("fits", "potential").replace("window", "linear") for s in paired_order(case)]


def local(tag):
    return tag.startswith("potential") or tag in ("prefix", "restart")


def main():
    case, *parents = sys.argv[1:]
    side, ranks, workers = CASES[case]
    job = int(os.environ["SLURM_JOB_ID"])
    serial = ranks == 1
    nodes = 1 if serial else 2
    require((ranks, workers, nodes) == tuple(int(os.environ["SLURM_"+key]) for key in
            ("NTASKS", "CPUS_PER_TASK", "JOB_NUM_NODES")), "Slurm layout")
    base = Path.cwd()
    out = base/f"potential-{job}"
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
            args.append("--potential" if local(tag) else "--linear")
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
                counts(lines, rank, tag.replace("potential", "linear"), side**3)
                offset = 2 if tag == "restart" else 0
                ticks = {"prefix": 2, "restart": 14}.get(tag, 16)
                active = [k for k in range(1, ticks+1) if (k+offset) % 4 and local(tag)]
                payload(lines, rank, active, side**3)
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
