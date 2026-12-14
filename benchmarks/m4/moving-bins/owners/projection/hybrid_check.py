"""Audit paired fixed-core trials, including timing and CPU masks."""
import argparse
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median

from verify import check_run, projected, require, trace
from halo.verify import FIELDS

HERE = Path(__file__).resolve().parent


def compact(folder):
    run = json.loads((folder/"team.json").read_bytes())
    for item in run["runs"]:
        nodes = {}
        reports = []
        for i in range(run["ranks"]):
            stem = folder/f"{item['name']}-{i}"
            lines = stem.with_suffix(".log").read_text().splitlines()
            bind, = [json.loads(v[8:]) for v in lines if v.startswith("binding ")]
            reports.append(dict(node=nodes.setdefault(bind["node"], len(nodes)), cpus=bind["cpus"],
                                trace=stem.with_suffix(".txt").read_text(),
                                stats=[v for v in lines if v.partition(" ")[0] in FIELDS],
                                predict=[v for v in lines if v.startswith(("GAS ", "FOLD "))],
                                screen=[v for v in lines if v.startswith("SCREEN ")],
                                halo=[v for v in lines if v.startswith("openmhd-halo ")]))
        item["reports"] = reports
    return run


def check(run, reference):
    ranks, threads = run["ranks"], run["threads"]
    require(ranks in (2, 4, 8, 16) and ranks*threads == 16, "fixed core count")
    for key in ("source", "binary"):
        require(run[key] == reference[key], "driver build")
    require(run["runner"] == hashlib.sha256((HERE/"hybrid.py").read_bytes()).hexdigest(),
            "hybrid launcher")
    ledger, ticks = trace(reference["segments"]["serial"]["reports"][0], 0, 16, False)
    order = ["stencil-0", "projection-0", "projection-1", "stencil-1", "stencil-2", "projection-2"]
    require([part["name"] for part in run["runs"]] == order, "repetition order")
    results = {"stencil": [], "projection": []}
    for item in run["runs"]:
        part = dict(deepcopy(item), ranks=ranks)
        pins = [set(), set()]
        for row in part["reports"]:
            cpus = row["cpus"]
            require(row["node"] in (0, 1) and len(cpus) == threads and min(cpus) >= 0,
                    "rank mask")
            pins[row["node"]].update(cpus)
            # The single-thread auditor also requires one unique rank key.
            row["cpus"] = [cpus[0]]
        require(list(map(len, pins)) == [8, 8], "overlapping or unbalanced CPU masks")
        method = item["name"].split("-")[0]
        if method == "projection":
            summary = projected(part, "direct", ticks, ledger, 4, 512, 1536)
        else:
            require(not any(row["screen"] for row in item["reports"]), "unexpected screen")
            summary = check_run(part, "direct", ticks, ledger, 4, 512, 1536)
        results[method].append(summary)

    reference_run = results["stencil"][0]
    out = {}
    for method, trials in results.items():
        for trial in trials:
            for field in ("cuts", "gas_bytes", "peak_gas", "prediction_bytes", "checkpoint_bytes"):
                require(trial[field] == reference_run[field], "changed workload or inputs")
            for field in ("advance_bytes", "total_bytes", "products", "actions"):
                require(trial.get(field) == trials[0].get(field), "inconsistent repeat")
        out[method] = dict(seconds=[t["seconds"] for t in trials],
                           median_wall=median(t["seconds"] for t in trials),
                           median_advance=median(t["max_advance_seconds"] for t in trials),
                           peak_kib=max(t["peak_kib"] for t in trials),
                           advance_bytes=trials[0]["advance_bytes"],
                           total_bytes=trials[0]["total_bytes"])
    return dict(job=run["job"], ranks=ranks, threads=threads, **out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--pack", type=Path)
    args = parser.parse_args()
    reference = json.loads(gzip.decompress(args.reference.read_bytes()))
    for path in args.paths:
        run = compact(path) if args.pack else json.loads(gzip.decompress(path.read_bytes()))
        result = check(run, reference)
        if args.pack:
            args.pack.mkdir(exist_ok=True, parents=True)
            data = json.dumps(run, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()
            (args.pack/f'team-{run["job"]}.json.gz').write_bytes(gzip.compress(data, mtime=0))
        print(json.dumps(result, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
