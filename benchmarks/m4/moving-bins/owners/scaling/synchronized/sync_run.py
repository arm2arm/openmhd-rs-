"""Run one allocation and check each execution against the serial image."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"potential"))
from potential_run import CASES, order as previous, require, sha
from review_slurm import assess

SOURCE = "a3dd25d1e5aa10ef30cfc43bb2246318f9cd45fd"
PROBE = "SYNCROWS {} mismatch checksum generation rollback restart retry"


def order(case):
    return [s.replace("potential", "sync").replace("linear", "potential") for s in previous(case)]


def uses_sync(tag):
    return tag.startswith("sync") or tag in ("prefix", "restart")


def checked(case, tag, part):
    # Both paths have local linear fits and subscribed potential rows.
    with tempfile.TemporaryDirectory() as tmp:
        return assess(case, tag.replace("sync", "potential"), part, Path(tmp))


def capture(out, tag, rank, nodes):
    lines = (out/f"{tag}-{rank}.log").read_text().splitlines()
    binding, = [json.loads(v[8:]) for v in lines if v.startswith("binding ")]
    keys = ("COST ", "DIVB ", "POTENTIAL ", "PLAN ", "FITS ", "LINEAR ", "MATRIX ",
            "PHASE ", "SYNCROWS ", "CLOSE ", f"openmhd-halo rank={rank} stage=moving-potential ")
    return dict(node=nodes.setdefault(binding["node"], len(nodes)), cpus=binding["cpus"],
                trace=(out/f"{tag}-{rank}.txt").read_text().splitlines(),
                diagnostics=[v for v in lines if v.startswith(keys)])


def profile(tag, part):
    """Check that the only work cut is dC/dt on the four closing ticks."""
    ranks = part["ranks"]
    offset = 2 if tag == "restart" else 0
    ticks = {"prefix": 2, "restart": 14}.get(tag, 16)
    closing = [t for t in range(1, ticks+1) if (t+offset) % 4 == 0]
    active = uses_sync(tag)
    work, totals, rows, sent = [], [], [], []
    times = []
    for rank, record in enumerate(part["reports"]):
        lines = record["diagnostics"]

        def records(key, steps):
            values = [v.split() for v in lines if v.startswith(key+" ")]
            require(len(values) == len(steps) and all(v[:3] == [key, str(rank), str(t)]
                    for v, t in zip(values, steps)), "missing or reordered "+key)
            return values

        phase = records("PHASE", range(1, ticks+1))
        closes = records("CLOSE", range(1, ticks+1))
        sync = records("SYNCROWS", closing if active else [])
        predicted = [v for v in lines if v.startswith(("POTENTIAL ", "MATRIX ", "CLOSE "))]
        size = int(phase[0][4])
        require(size in (64, 512, 4096), "unsupported cell count")
        run_rows = []
        owned = []
        seconds = 0.
        for t, row in enumerate(phase, 1):
            require(len(row) == 12 and int(row[3]) == part["threads"] and int(row[4]) == size
                    and all(0 <= float(v) < math.inf for v in row[7:]), "phase profile")
            derivative, physical = map(int, row[5:7])
            require(0 <= derivative <= physical <= size, "derivative range")
            if t not in closing:
                require(derivative == physical, "intermediate derivative cut")
                continue
            seconds += float(row[8])
            here = int(closes[t-1][-1])
            require(0 <= here < size and physical == size, "synchronized field")
            require(derivative == (here if active else size), "synchronized derivative ownership")
            if active:
                require(sync[len(run_rows)][3:] == ["1", str(here), str(size)],
                        "synchronized row witness")
            run_rows.append(derivative)
            owned.append(here)
        rows.append(run_rows)
        sent.append(owned)
        times.append(seconds)
        cost, = [v.split() for v in lines if v.startswith("COST ")]
        # A 64-byte envelope and a length-prefixed 32-byte stage digest
        # are the only additional words received for each remote cell.
        extra = 104 * sum(size-k for k in owned) if active else 0
        totals.append(int(cost[-1])-extra)
        work.append((record["node"], record["cpus"], predicted, int(cost[4])))
    require(all(sum(c) == size for c in zip(*sent)), "closing cell inventory")
    require(all(sum(c) == (size if active else size*ranks) for c in zip(*rows)),
            "closing derivative inventory")
    return ((work, totals), dict(sync_geometry_s=max(times),
            sync_rows=sum(map(sum, rows)), peak_rows=max(map(sum, rows)),
            validation_bytes=104*len(closing)*size*(ranks-1) if active else 0))


def main():
    case, *parents = sys.argv[1:]
    side, ranks, workers = CASES[case]
    job = int(os.environ["SLURM_JOB_ID"])
    serial = ranks == 1
    nodes = min(2, ranks)
    require((ranks, workers, nodes) == tuple(int(os.environ["SLURM_"+key]) for key in
            ("NTASKS", "CPUS_PER_TASK", "JOB_NUM_NODES")), "Slurm layout")
    base = Path.cwd()
    out = base/f"sync-{job}"
    out.mkdir()
    report = dict(job=job, case=case, side=side, source=(base/"revision").read_text().strip(),
                  binary=sha(base/"driver"), toolchain=(base/"toolchain").read_text().splitlines(),
                  runner=sha(Path(__file__)), affinity=sha(base/"affinity.py"), runs={})
    require(report["source"] == SOURCE, "unexpected solver")

    def reference(key, tag):
        path = Path(parents.pop(0)).resolve()
        proof = json.loads((path/"run.json").read_bytes())
        require(all(proof[k] == report[k] for k in ("side", "binary", "source", "runner",
                "affinity", "toolchain")) and proof["case"] == key and
                proof["runs"][tag]["checkpoint"] == sha(path/tag), "reference mismatch")
        report[tag] = proof["job"]
        return path/tag, checked(key, tag, proof["runs"][tag])[0]

    seed = "new"
    if not serial:
        image, expected = reference(f"s{side}" if side != 4 else "gas", "serial")
        if case == "prefix":
            expected = expected[0][:2], []
        elif case == "restart":
            prefix, history = reference("prefix", "prefix")
            require(history == (expected[0][:2], []), "restart prefix")
            seed, expected = str(prefix), (expected[0][2:], [])
    require(not parents, "unexpected input")

    hosts = {}
    placement = None
    repeated = None
    for tag in order(case):
        args = ["srun", "--exact", "--mpi=pmix_v4", "--cpu-bind=cores", "--kill-on-bad-exit=1",
                f"--cpus-per-task={workers}", f"--nodes={nodes}", f"--ntasks={ranks}",
                f"--ntasks-per-node={ranks//nodes}", f"--error={tag}-%t.log", f"--output={tag}-%t.txt",
                sys.executable, "-B", str(base/"affinity.py"), str(base/"driver"),
                "serial" if serial else str(workers)]
        if side != 4:
            args.append("--scaling")
        if not serial:
            args.append("--potential")
            if uses_sync(tag):
                args.append("--sync-rows")
        args += ["wave" if side != 4 else "irregular", "switch" if side != 4 else "mixed", seed,
                 "pending" if tag == "prefix" else "end", tag, "forced" if serial else "assembly"]
        if side == 16:
            args.append("16")
        start = time.monotonic()
        subprocess.run(args, cwd=out, check=True, timeout=900)
        seconds = time.monotonic()-start
        part = dict(ranks=ranks, threads=workers, policy="forced" if serial else "assembly",
                    checkpoint=sha(out/tag), seconds=seconds,
                    reports=[capture(out, tag, i, hosts) for i in range(ranks)])
        trace, work, _ = checked(case, tag, part)
        if not serial:
            require(trace == expected, "different serial trace")
            if tag != "prefix":
                require(image.read_bytes() == (out/tag).read_bytes(), "native image")
            identity, _ = profile(tag, part)
            if repeated is None:
                repeated = identity
            require(identity == repeated, "changed payload, calls or allocation")
            if placement is None:
                placement = work
            require(placement == work, "placement, cuts or fits changed")
        report["runs"][tag] = part
        print(tag, seconds, part["checkpoint"], flush=True)
    (out/"run.json").write_text(json.dumps(report, allow_nan=False)+"\n")


if __name__ == "__main__":
    main()
