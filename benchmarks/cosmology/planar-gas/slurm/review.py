"""Replay the Newton receipt comparisons. Does not launch a simulation."""

import csv
import gzip
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parents[4] / "tests/reference/c1_planar_gas"
CLUSTER = HERE / "104cc5672f"
REANA = HERE / "940690b03e"


def read(path):
    return json.loads(path.read_bytes())


def check(ok, label):
    if not ok:
        raise ValueError(label)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def check_ranks(stats, ranks, threads, sweep):
    check([s["rank"] for s in stats] == list(range(ranks)), "rank inventory")
    if sweep or ranks > 1:
        check(all(s["work"] > 0 for s in stats), "empty rank")
    if ranks > 1:
        check(all(s.get("bytes", s.get("received")) > 0 for s in stats), "empty exchange")
    if sweep:
        keys = set()
        for row in stats:
            binding = row["binding"]
            check(len(binding["cpus"]) == threads, "thread allocation")
            keys.update((binding["node"], c) for c in binding["cpus"])
        check(len(keys) == threads * ranks, "overlapping rank masks")
        if ranks > 1:
            for host in ("nnew001", "nnew002"):
                check(sum(h == host for h, _ in keys) == 48, "node layout")


def matrix():
    m = read(CLUSTER / "run-1678.json")
    check(m["revision"].startswith(REANA.name) and m["curve"] == "peano-hilbert", "matrix source")
    check(set(m["cases"]) == {"kdk", "lloyd", "curl-flux3", "alfven"}, "matrix cases")
    for name, c in m["cases"].items():
        a, b = c["one"], c["multi"]
        check(
            c["passed"]
            and a["inputs"] == b["inputs"]
            and a["outputs"] == b["outputs"]
            and b["outputs"],
            "matrix " + name,
        )
        check_ranks(b["stats"], 96, 1, False)
        print(name, round(a["wall"], 2), round(b["wall"], 2))


def compare_ledgers(reference, primary):
    def ledger(path, expected):
        content = gzip.decompress(path.read_bytes())
        check(sha(content) == expected, "ledger hash")
        return list(csv.DictReader(content.decode().splitlines()))

    a = ledger(REANA / "adaptive-steps.gz", reference["run"]["ledger"]["raw"])
    b = ledger(CLUSTER / "gas-1680-steps.gz", primary["ledger"])
    check(len(a) == len(b) == primary["steps"] and a[0].keys() == b[0].keys(), "ledger shape")
    diffs = []
    for x, y in zip(a, b):
        for key in x:
            if x[key] != y[key]:
                delta = abs(float(x[key]) - float(y[key]))
                check(key == "momentum_error" and delta <= math.ulp(float(x[key])), "step mismatch")
                diffs.append((x["step"], delta))
    print("Nonidentical REANA diagnostic values", diffs)


def coupled(baseline, run, sweep):
    check(
        run["revision"].startswith(CLUSTER.name) and run["hosts"] == "nnew[001-002]", "gas source"
    )
    for k in ("revision", "binary", "initial_sha256", "epochs_sha256", "profile", "cap", "curve"):
        check(run[k] == baseline[k], k)
    reference = read(REANA / "report.json")["cases"]["adaptive"]
    primary = baseline["runs"][0]
    check(
        primary["frames"] == reference["run"]["frames"]["raw"]
        and primary["cells"] == reference["final_cells"]
        and primary["steps"] == reference["steps"]
        and primary["epochs"] == len(reference["history"]),
        "REANA frames",
    )
    if not sweep:
        check(
            sha(gzip.decompress((CLUSTER / "initial.csv.gz").read_bytes()))
            == run["initial_sha256"]
            == reference["run"]["initial_sha256"],
            "initial conditions",
        )
        check(sha((CLUSTER / "epochs.txt").read_bytes()) == run["epochs_sha256"], "output epochs")
        compare_ledgers(reference, primary)
    else:
        check(run["baseline"] == baseline["job"], "sweep baseline")
    expected = (
        [(1, 8), (1, 24), (1, 48), (2, 48), (4, 24), (8, 12), (16, 6), (24, 4), (48, 2), (96, 1)]
        if sweep
        else [(1, 1), (96, 1), (8, 12)]
    )
    check([(v["ranks"], v["threads"]) for v in run["runs"]] == expected, "missing layout")
    for v in run["runs"]:
        check(
            v["matched"]
            and all(
                v[k] == primary[k]
                for k in ("frames", "ledger", "steps", "cells", "epochs", "errors", "peak_final")
            ),
            "divergent layout",
        )
        stats = v["rank_stats"]
        check_ranks(stats, v["ranks"], v["threads"], sweep)
        check(sum(s["received"] for s in stats) == v["bytes"], "traffic count")
        work = [s["work"] for s in stats]
        ratio = max(work) * len(stats) / sum(work) if sum(work) else 0
        print(
            f"{v['ranks']} × {v['threads']}   {v['wall']:.2f} s   "
            f"{v['bytes'] / 2**30:.3f} GiB   max/mean work {ratio:.3f}"
        )


if __name__ == "__main__":
    matrix()
    base = read(CLUSTER / "gas-1680.json")
    coupled(base, base, False)
    coupled(base, read(CLUSTER / "gas-1682.json"), True)
