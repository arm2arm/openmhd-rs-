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

SOURCE = "bc7ecaaf8d1836d8785d8c7d06f8e39e63ebff92"
PROBE = "PEERS {} modes field row column retry"


def order(case):
    return [s.replace("potential", "peers").replace("linear", "potential") for s in previous(case)]


def uses_peers(tag):
    return tag.startswith("peers") or tag in ("prefix", "restart")


def checked(case, tag, part):
    # Both paths have local linear fits and subscribed potential rows.
    with tempfile.TemporaryDirectory() as tmp:
        return assess(case, tag.replace("peers", "potential"), part, Path(tmp))


def capture(out, tag, rank, nodes):
    lines = (out/f"{tag}-{rank}.log").read_text().splitlines()
    binding, = [json.loads(v[8:]) for v in lines if v.startswith("binding ")]
    keys = ("COST ", "DIVB ", "POTENTIAL ", "PLAN ", "FITS ", "LINEAR ", "MATRIX ",
            "PHASE ", "SUBSCRIBE ", "REPEATED ", f"openmhd-halo rank={rank} stage=moving-potential ")
    return dict(node=nodes.setdefault(binding["node"], len(nodes)), cpus=binding["cpus"],
                trace=(out/f"{tag}-{rank}.txt").read_text().splitlines(),
                diagnostics=[v for v in lines if v.startswith(keys)])


def profile(tag, part):
    """Audit the repeated maps separately from variable solver payloads."""
    stages = ("screen-row", "screen-column", "screen-products", "screen-sum")
    ranks = part["ranks"]
    peers = int(uses_peers(tag))
    setup, potential, entries, elapsed = [], [], [], []
    payload, bindings, predicted, totals = [], [], [], []
    validation = received = 0
    for rank, record in enumerate(part["reports"]):
        lines = record["diagnostics"]
        bindings.append((record["node"], record["cpus"]))
        predicted.append([v for v in lines if v.startswith("POTENTIAL ")])
        steps = [v.split() for v in lines if v.startswith("SUBSCRIBE ")]
        require(len(steps) == 16, "setup coverage")
        ns = []
        for tick, row in enumerate(steps, 1):
            require(len(row) == 6 and row[:4] == ["SUBSCRIBE", str(rank), str(tick), str(peers)],
                    "setup clock or mode")
            a, b = map(int, row[4:])
            require(a >= 0 and b >= 0 and (tick % 4 or a == b == 0), "setup scope")
            ns.append((a, b))
        setup.append(sum(v for _, v in ns)*1.e-9)
        potential.append(sum(v for v, _ in ns)*1.e-9)
        rows = [v.split() for v in lines if v.startswith("REPEATED ")]
        require(len(rows) == len(stages), "projection coverage")
        edges = extra = 0
        seconds = 0.
        plans = sum(b > 0 for _, b in ns)
        require(0 < plans <= 12, "projection samples")
        for stage, row in zip(stages, rows):
            require(len(row) == 9 and row[:3] == ["REPEATED", str(rank), stage],
                    "projection stage or rank")
            count, processed, check, calls, size = map(int, row[3:8])
            vector = stage in stages[:2]
            width = 24 if vector else 8
            require(count == plans and processed > 0 and calls > 0 and size >= 0
                    and size % width == 0 and 0 <= float(row[8]) < math.inf,
                    "projection traffic")
            require(check == peers * int(vector) * plans * (ranks-1) * 32, "peer key bytes")
            if vector:
                edges += processed
            payload.append((count, calls, size, None if vector else processed))
            extra += check
            received += size
            seconds += float(row[8])
        cost, = [v.split() for v in lines if v.startswith("COST ")]
        totals.append(int(cost[-1])-extra)
        validation += extra
        entries.append(edges)
        elapsed.append(seconds)
    return ((bindings, predicted, payload, totals),
            dict(projection_s=max(setup), potential_s=max(potential), exchange_s=max(elapsed),
                 directed_entries=sum(entries), max_entries=max(entries),
                 payload_bytes=received, validation_bytes=validation))


def main():
    case, *parents = sys.argv[1:]
    side, ranks, workers = CASES[case]
    job = int(os.environ["SLURM_JOB_ID"])
    serial = ranks == 1
    nodes = min(2, ranks)
    require((ranks, workers, nodes) == tuple(int(os.environ["SLURM_"+key]) for key in
            ("NTASKS", "CPUS_PER_TASK", "JOB_NUM_NODES")), "Slurm layout")
    base = Path.cwd()
    out = base/f"peers-{job}"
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
            args.append("--peers" if uses_peers(tag) else "--potential")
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
            if side != 4:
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
