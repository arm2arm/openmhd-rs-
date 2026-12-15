"""Paired supported and compact Lloyd predictions in one allocation."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/"scaling"/"synchronized"))
from sync_run import CASES, capture as basic, checked, profile, require, sha


SOURCE = "0f57653762d9fdbea5b13a9491b7b3251f740e9c"
PROBE = "COMPACT {} mismatch checksum generation path drift rollback retry"
ORDER = {"gas": ["serial"], "s8": ["serial"], "prefix": ["prefix"], "restart": ["restart"],
         "irregular": ["sync", "compact"], "small": ["compact", "sync"]}


def capture(folder, tag, rank, nodes):
    report = basic(folder, tag, rank, nodes)
    lines = (folder/f"{tag}-{rank}.log").read_text().splitlines()
    report["diagnostics"].extend(v for v in lines if v.startswith(("WINDOW ", "CLIP ")))
    return report


def synced(tag):
    return "sync" if tag == "compact" else tag


def measure(case, tag, part):
    """The actual receive counter includes every remote copy and framing."""
    trace, cuts, item = checked(case, synced(tag), part)
    if tag == "serial":
        return trace, None, item
    (work, _), _ = profile(synced(tag), part)
    ranks = part["ranks"]
    offset = 2 if tag == "restart" else 0
    count = {"prefix": 2, "restart": 14}.get(tag, 16)
    motion = []
    inventories = []
    for rank, record in enumerate(part["reports"]):
        def rows(name):
            result = [s.split() for s in record["diagnostics"] if s.startswith(name+" ")]
            require(len(result) == count and all(r[:3] == [name, str(rank), str(i+1)]
                    for i, r in enumerate(result)), name+" clock")
            return result
        total = 0.
        inventory = []
        for tick, (body, drift) in enumerate(zip(rows("WINDOW"), rows("CLIP"), strict=True)):
            require(len(body) == 12 and len(drift) == 9
                    and all(0 <= float(x) < math.inf for x in body[9:]+drift[8:]), "timing")
            total += float(body[9])
            local, proofs, clips, size, paths, verdicts = map(int, body[3:9])
            if case != "small" and (tick + offset) % 4 == 0:
                require((local, proofs, clips, paths, verdicts) ==
                        (128//ranks, 64//ranks, 128, 64, 64*33) and size > 0, "prediction coverage")
            else:
                require((local, proofs, clips, size, paths, verdicts) == (0,)*6, "unexpected opening")
            inventory.append((clips, size, paths, verdicts))
        motion.append(total)
        inventories.append(inventory)
    require(all(v == inventories[0] for v in inventories), "different opening totals")
    wires = sum((size+17*clips+16*ranks)*(ranks-1) for clips, size, _, _ in inventories[0] if clips)
    item.update(prediction_bytes=wires, motion_s=max(motion), wall_s=part["seconds"])
    drift = [[s.split()[:8] for s in r["diagnostics"] if s.startswith("CLIP ")]
             for r in part["reports"]]
    return trace, (work, cuts, drift), item


def compare(case, results):
    require(list(results) == ORDER[case], "launch order")
    if case in ("small", "irregular"):
        (left, old, a), (right, new, b) = results["sync"], results["compact"]
        require(left == right, "different scientific history")
        require(old == new, "different cuts, allocation, drift work or ownership")
        saved = a["prediction_bytes"] - b["prediction_bytes"]
        require((saved > 0 if case == "irregular" else saved == 0)
                and a["received_bytes"]-b["received_bytes"] == saved, "unexplained traffic")
        require(a["halo_bytes"] == b["halo_bytes"] and a["max_rows"] == b["max_rows"], "halo")
    return {k: v[2] for k, v in results.items()}


def main():
    case, *parents = sys.argv[1:]
    side, ranks, workers = CASES[case]
    job = int(os.environ["SLURM_JOB_ID"])
    serial = ranks == 1
    nodes = min(2, ranks)
    require((ranks, workers, nodes) == tuple(int(os.environ["SLURM_"+key]) for key in
            ("NTASKS", "CPUS_PER_TASK", "JOB_NUM_NODES")), "Slurm layout")
    base = Path.cwd()
    out = base/f"lloyd-{job}"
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
        return path/tag, measure(key, tag, proof["runs"][tag])[0]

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
    results = {}
    for tag in ORDER[case]:
        args = ["srun", "--exact", "--mpi=pmix_v4", "--cpu-bind=cores", "--kill-on-bad-exit=1",
                f"--cpus-per-task={workers}", f"--nodes={nodes}", f"--ntasks={ranks}",
                f"--ntasks-per-node={ranks//nodes}", f"--error={tag}-%t.log", f"--output={tag}-%t.txt",
                sys.executable, "-B", str(base/"affinity.py"), str(base/"driver"),
                "serial" if serial else str(workers)]
        if side != 4:
            args.append("--scaling")
        if not serial:
            args.extend(["--potential", "--sync-rows"])
            if tag != "sync":
                args.append("--compact-lloyd")
        args += ["wave" if side != 4 else "irregular", "switch" if side != 4 else "mixed", seed,
                 "pending" if tag == "prefix" else "end", tag, "forced" if serial else "assembly"]
        start = time.monotonic()
        subprocess.run(args, cwd=out, check=True, timeout=900)
        seconds = time.monotonic()-start
        part = dict(ranks=ranks, threads=workers, policy="forced" if serial else "assembly",
                    checkpoint=sha(out/tag), seconds=seconds,
                    reports=[capture(out, tag, i, hosts) for i in range(ranks)])
        results[tag] = measure(case, tag, part)
        trace = results[tag][0]
        if not serial:
            require(trace == expected, "different serial trace")
            if tag != "prefix":
                require(image.read_bytes() == (out/tag).read_bytes(), "native image")
        report["runs"][tag] = part
        print(tag, seconds, part["checkpoint"], flush=True)
    print(compare(case, results), flush=True)
    (out/"run.json").write_text(json.dumps(report, allow_nan=False)+"\n")


if __name__ == "__main__":
    main()
