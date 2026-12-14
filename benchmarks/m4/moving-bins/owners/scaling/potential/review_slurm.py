"""Collect paired Slurm trials or recompute their summary from portable traces."""
import gzip
import json
import math
from pathlib import Path
from statistics import median
import sys
import tempfile

from potential_run import CASES, SOURCE, counts, gas_trace, local, order, require, science, sha
from verify import REFERENCE, payload


def collect(base):
    jobs = {}
    for entry in (base / "potential.jobs").read_text().splitlines():
        job, case, *_ = entry.split()
        require(case not in jobs, "duplicate allocation")
        require((base/f"potential-{job}.log").read_text().splitlines()[-1] == f"COMPLETE {job}",
                "missing Slurm completion")
        if case in ("direct", "relay"):
            rows = [(base/f"fault-{job}-{rank}.txt").read_text().strip() for rank in range(4)]
            jobs[case] = dict(job=int(job), probes=rows)
            continue
        folder = base/f"potential-{job}"
        run = json.loads((folder/"run.json").read_bytes())
        require(run["job"] == int(job) and run["case"] == case, "job identity")
        nodes = {}
        for tag, part in run["runs"].items():
            require(sha(folder/tag) == part["checkpoint"], "changed native file")
            part["reports"] = []
            for rank in range(part["ranks"]):
                lines = (folder/f"{tag}-{rank}.log").read_text().splitlines()
                binding, = [json.loads(v[8:]) for v in lines if v.startswith("binding ")]
                keys = ("COST ", "DIVB ", "POTENTIAL ", "PLAN ", "FITS ", "LINEAR ", "MATRIX ",
                        "PHASE ", f"openmhd-halo rank={rank} stage=moving-potential ")
                part["reports"].append(dict(
                    node=nodes.setdefault(binding["node"], len(nodes)), cpus=binding["cpus"],
                    trace=(folder/f"{tag}-{rank}.txt").read_text().splitlines(),
                    diagnostics=[v for v in lines if v.startswith(keys)]))
        jobs[case] = run
    return jobs


def assess(case, tag, part, folder):
    side, ranks, workers = CASES[case]
    require(part["ranks"] == ranks == len(part["reports"]) and part["threads"] == workers
            and part["policy"] == ("forced" if ranks == 1 else "assembly")
            and 0 < part["seconds"] < math.inf, "rank setup")
    n = side**3
    offset = 2 if tag == "restart" else 0
    ticks = {"prefix": 2, "restart": 14}.get(tag, 16)
    active = [k for k in range(1, ticks+1) if local(tag) and (k+offset) % 4]
    pins = set()
    traces, costs, rows, cuts = [], [], [], []
    for rank, record in enumerate(part["reports"]):
        assigned = {(record["node"], i) for i in record["cpus"]}
        require(len(assigned) == workers and not assigned & pins, "rank affinity")
        pins.update(assigned)
        lines = record["diagnostics"]
        for ext, raw in (("txt", record["trace"]), ("log", lines)):
            (folder/f"{tag}-{rank}.{ext}").write_text("\n".join(raw)+"\n")
        if side == 4:
            trace = gas_trace(folder, tag, rank), []
        else:
            trace = science(folder, tag, rank, side)
        require(trace[0][-1][-1] == part["checkpoint"], "native digest")
        traces.append(trace)
        cost, = [v.split() for v in lines if v.startswith("COST ")]
        require(len(cost) == 6 and cost[1] == str(rank) and 0 < float(cost[2]) < math.inf
                and int(cost[5]) >= 0, "advance timing")
        costs.append((float(cost[2]), int(cost[5])))
        if ranks > 1:
            counts(lines, rank, tag.replace("potential", "linear"), n)
        rows.append(payload(lines, rank, active, n))
        cuts.append([v for v in lines if v.startswith(("PLAN ", "FITS ", "LINEAR "))])
    require(len({host for host, _ in pins}) == min(2, ranks), "node count")
    require(all(t == traces[0] for t in traces), "rank differences")
    largest, traffic = 0, 0
    for tick in zip(*rows):
        require(sum(x[0] for x in tick) == n and sum(x[1] for x in tick) == sum(x[2] for x in tick),
                "ownership or row balance")
        largest = max(largest, max(x[0]+x[1] for x in tick))
        traffic += 48 * sum(x[1] for x in tick)
    item = dict(advance=max(x[0] for x in costs), received_bytes=sum(x[1] for x in costs),
                max_rows=largest if local(tag) else n, halo_bytes=traffic)
    return traces[0], (pins, cuts), item


def summarize(jobs):
    require(set(jobs) == set(CASES) | {"direct", "relay"}, "job coverage")
    require(len({run["job"] for run in jobs.values()}) == len(jobs), "repeated job")
    for mode in ("direct", "relay"):
        require(jobs[mode]["probes"] == [f"POTENTIAL {i} modes field row column retry"
                for i in range(4)], "rollback probes")
    summary, serial = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        for case, (side, ranks, workers) in CASES.items():
            run = jobs[case]
            require(run["source"] == SOURCE and run["side"] == side and run["case"] == case
                    and run["runner"] == sha(Path(__file__).with_name("potential_run.py"))
                    and all(run[k] == jobs["gas"][k] for k in ("binary", "affinity", "toolchain"))
                    and list(run["runs"]) == order(case), "solver or launch order")
            if ranks > 1:
                require(run["serial"] == jobs["gas" if side == 4 else f"s{side}"]["job"],
                        "serial dependency")
            if case == "restart":
                require(run["prefix"] == jobs["prefix"]["job"], "restart dependency")
            reference = None
            groups = {}
            for tag, part in run["runs"].items():
                trace, work, item = assess(case, tag, part, Path(tmp))
                if ranks == 1:
                    serial[side] = trace
                else:
                    baseline = serial[side]
                    if case == "prefix":
                        baseline = baseline[0][:2], []
                    if case == "restart":
                        baseline = baseline[0][2:], []
                    require(trace == baseline, "serial comparison")
                    if reference is None:
                        reference = work
                    require(work == reference, "changed placement, balance or fits")
                label = "serial" if ranks == 1 else "potential" if local(tag) else "linear"
                groups.setdefault(label, []).append(item)
            summary[case] = {}
            for label, trials in groups.items():
                samples = [v["advance"] for v in trials]
                metrics = {k: v for k, v in trials[0].items() if k != "advance"}
                require(all(all(t[k] == v for k, v in metrics.items()) for t in trials),
                        "changed traffic between trials")
                summary[case][label] = dict(trials=len(trials), advance_s=median(samples),
                                            range_s=[min(samples), max(samples)], **metrics)
    return summary


def archived():
    return json.loads(gzip.decompress((REFERENCE/"slurm.json.gz").read_bytes()))


if __name__ == "__main__":
    if len(sys.argv) == 1:
        print(json.dumps(summarize(archived()), indent=2, allow_nan=False))
    else:
        results = collect(Path(sys.argv[1]))
        analysis = summarize(results)
        Path("slurm.json.gz").write_bytes(gzip.compress(
            json.dumps(results, allow_nan=False).encode(), mtime=0))
        Path("slurm-summary.json").write_text(json.dumps(analysis, allow_nan=False, indent=2)+"\n")
