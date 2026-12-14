"""Verify the native comparison or replay the anonymized rank logs."""
import gzip
import json
from pathlib import Path
import re
from statistics import median
import sys

from peer_run import (CASES, PROBE, SOURCE, capture, checked, order, profile, require, sha,
                      uses_peers)

HERE = Path(__file__).resolve().parent
REFERENCE = (HERE / "../../../../../../tests/reference/m3_projection_peers").resolve() / SOURCE[:10]


def collect(base):
    jobs = {}
    for entry in (base/"peers.jobs").read_text().splitlines():
        job, case, *_ = entry.split()
        require(case not in jobs, "duplicate allocation")
        require((base/f"peers-{job}.log").read_text().splitlines()[-1] == f"COMPLETE {job}",
                "missing Slurm completion")
        if case == "direct":
            rows = [(base/f"fault-{job}-{rank}.txt").read_text().strip() for rank in range(4)]
            jobs[case] = dict(job=int(job), probes=rows, binary=sha(base/"faults"))
            continue
        folder = base/f"peers-{job}"
        run = json.loads((folder/"run.json").read_bytes())
        require(run["job"] == int(job) and run["case"] == case and
                run["binary"] == sha(base/"driver") and run["affinity"] == sha(base/"affinity.py")
                and run["toolchain"] == (base/"toolchain").read_text().splitlines(), "job identity")
        nodes = {}
        for tag, part in run["runs"].items():
            require(sha(folder/tag) == part["checkpoint"], "changed native file")
            require(part["reports"] == [capture(folder, tag, i, nodes) for i in range(part["ranks"])],
                    "changed rank evidence")
            if part["ranks"] > 1 and tag != "prefix":
                serial = base/f"peers-{run['serial']}"/"serial"
                require(serial.read_bytes() == (folder/tag).read_bytes(), "changed serial image")
        jobs[case] = run
    return jobs


def statistics(trials):
    result = {"trials": len(trials)}
    for k in trials[0]:
        samples = [v[k] for v in trials]
        if k.endswith("_s"):
            result[k] = dict(median=median(samples), bounds=[min(samples), max(samples)],
                             samples=samples)
        else:
            require(len(set(samples)) == 1, "changed traffic between trials")
            result[k] = samples[0]
    return result


def summarize(jobs):
    require(set(jobs) == set(CASES) | {"direct"}, "job coverage")
    require(len({v["job"] for v in jobs.values()}) == len(jobs), "duplicate job")
    require(jobs["direct"]["probes"] == [PROBE.format(i) for i in range(4)], "fault controls")
    require(all(re.fullmatch("[a-f0-9]{64}", s) for s in
                (jobs["direct"]["binary"], jobs["gas"]["binary"], jobs["gas"]["affinity"])),
            "binary or affinity hash")
    summary, serial = {}, {}
    for case, (side, ranks, _) in CASES.items():
        run = jobs[case]
        require(run["source"] == SOURCE and run["side"] == side and run["case"] == case
                and run["runner"] == sha(HERE/"peer_run.py") and list(run["runs"]) == order(case)
                and all(run[k] == jobs["gas"][k] for k in ("binary", "affinity", "toolchain")),
                "solver or launch order")
        if ranks > 1:
            require(run["serial"] == jobs["gas" if side == 4 else f"s{side}"]["job"],
                    "serial dependency")
        if case == "restart":
            require(run["prefix"] == jobs["prefix"]["job"], "restart dependency")
        baseline = None
        groups = {}
        for tag, part in run["runs"].items():
            trace, work, item = checked(case, tag, part)
            item["advance_s"] = item.pop("advance")
            label = "serial"
            if ranks == 1:
                serial[side] = trace
            else:
                label = "peers" if uses_peers(tag) else "potential"
                expected = serial[side]
                if case == "prefix":
                    expected = expected[0][:2], []
                if case == "restart":
                    expected = expected[0][2:], []
                require(trace == expected, "serial comparison")
                identity = None
                if side != 4:
                    identity, metrics = profile(tag, part)
                    item.update(metrics)
                if baseline is None:
                    baseline = work, identity
                require(baseline == (work, identity), "changed bindings, cuts, fits or payloads")
            groups.setdefault(label, []).append(item)
        summary[case] = {label: statistics(t) for label, t in groups.items()}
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
