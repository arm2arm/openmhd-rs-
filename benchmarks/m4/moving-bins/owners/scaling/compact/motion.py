"""Audit sparse motion against each supported geometry control and raw rate check."""
import json
import math
from pathlib import Path
import sys

from supported import (DIRECT_CASES, FIELDS, require, scan as geometry_scan, sha,
                       summarize as geometry_summary)

SOURCE = "a32ee4bb32b9f4679714cadaee3c70855ca0107e"
REFERENCE = "3bdd62c9121e65dda125cc80e0fb25219c1a453db3a127269b5c37164c0c8357"
COUNTS = ("rank", "imports", "validation", "payload", "faces", "cells")
RESIDUALS = ("volume", "cell", "face")


def scan(folder, kind, side, ranks, workers, job):
    record = geometry_scan(folder, kind, side, ranks, workers, job)
    rates = []
    for rank in range(ranks):
        lines = (folder/f"rank-{rank}.txt").read_text().splitlines()
        line, = [v for v in lines if v.startswith("RATES ")]
        fields = line.split()[1:]
        values = dict(zip(COUNTS, map(int, fields[:6]), strict=True))
        values.update(zip(RESIDUALS, map(float, fields[6:]), strict=True))
        rates.append(values)
    record.update(rates=rates, collector=record["verifier"], verifier=sha(Path(__file__)))
    return record


def verify(record, previous):
    require(record["source"] == SOURCE and record["case"] in DIRECT_CASES, "campaign")
    control, = [r for r in previous["records"] if r["case"] == record["case"]]
    require(record["collector"] == control["verifier"], "changed geometry reader")
    kind, n, p, w = record["case"].split()
    n, p, w = int(n)**3, int(p), int(w)
    rows, rates = record["rows"], record["rates"]
    require(len(rows) == len(rates) == p, "missing rank")
    require(len({(r["node"], cpu) for r in rows for cpu in r["cpus"]}) == p*w, "overlap")
    for i, (row, rate, old) in enumerate(zip(rows, rates, control["rows"], strict=True)):
        require(row["rank"] == i and row["node"] == old["node"] and len(row["cpus"]) == w
                and row["ns"] > 0 and row["control_ns"] > 0, "binding")
        require(all(row[k] == old[k] for k in FIELDS if not k.endswith("ns")), "geometry regression")
        require(set(rate) == set(COUNTS+RESIDUALS) and
                all(type(rate[k]) is int and rate[k] >= 0 for k in COUNTS), "rate record")
        require(rate["rank"] == i and rate["faces"] == row["faces"]
                and rate["cells"] == row["cells"], "rate inventory")
        imports = rate["imports"]
        require(imports <= n-row["cells"] and
                (kind != "irregular" or imports == row["imported"]) and
                (p == 1 or n == 1 or imports > 0) and
                (row["cells"] != 0 or imports == 0), "subscriptions")
        require(rate["validation"] == 32*(p-1) and rate["payload"] == 72*imports, "peer traffic")
        require(all(math.isfinite(rate[k]) and 0 <= rate[k] <= 2e-12 for k in RESIDUALS),
                "volume closure or boost")
    return dict(cells=n, incident=sum(r["faces"] for r in rates),
                subscribed=sum(r["imports"] for r in rates),
                validation=sum(r["validation"] for r in rates),
                payload=sum(r["payload"] for r in rates),
                dense=72*n*(p-1), peak={k: max(r[k] for r in rates) for k in RESIDUALS})


def summarize(records, previous):
    require(geometry_summary(previous["records"]) == previous["summary"], "previous archive")
    require(sorted(r["case"] for r in records) == sorted(DIRECT_CASES), "incomplete matrix")
    require(len({r["job"] for r in records}) == len(records) and
            len({(r["binary"], r["verifier"]) for r in records}) == 1, "build or job identity")
    results = {r["case"]: verify(r, previous) for r in records}
    require(results["irregular 8 4 1"] == results["irregular 8 4 2"], "hybrid replay")
    return results


if __name__ == "__main__":
    path = Path(sys.argv[1])
    record = scan(path, sys.argv[2], *map(int, sys.argv[3:]))
    prior = Path("previous.json")
    require(sha(prior) == REFERENCE, "reference archive")
    print(verify(record, json.loads(prior.read_bytes())))
    (path/"record.json").write_text(json.dumps(record, allow_nan=False)+"\n")
