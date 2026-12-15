"""Audit MPI sweep ledgers, canonical producer counts and independent layout replays."""
import json
import math
from pathlib import Path
import re
import sys
from functools import reduce
from operator import xor

from motion import DIRECT_CASES, FIELDS, require, scan as motion_scan, sha

SOURCE = "8fe4c3ee1ced69dc244b9f89c272728432f2422f"
REFERENCE = "dd56680da2648cd92849b8a2961d11cc9dfad85e2374443427c0679af2a81984"
CASES = DIRECT_CASES + ("irregular 16 16 1", "irregular 16 16 2", "irregular 16 32 1")
STAGES = ("euler", "heun")
INDEX = ("rank", "cells", "start", "end", "incident", "written", "born", "lost", "unequal")
METRICS = ("raw", "relative", "gcl", "condition", "condition_error", "correction",
           "exchange", "increment", "uniform")
GLOBAL = METRICS[:5]


def scan(folder, kind, side, ranks, workers, job):
    record = motion_scan(folder, kind, side, ranks, workers, job)
    ledger = {s: [] for s in STAGES}
    for rank in range(ranks):
        raw = (folder/f"rank-{rank}.txt").read_text().splitlines()
        lines = [line.split()[1:] for line in raw if line.startswith("SWEEP ")]
        require(tuple(row[0] for row in lines) == STAGES, "missing or repeated stage")
        for stage, *values in lines:
            fields = dict(zip(INDEX, map(int, values[:len(INDEX)]), strict=True))
            fields.update(zip(METRICS, map(float, values[len(INDEX):-1]), strict=True))
            ledger[stage].append(dict(fields, digest=values[-1]))
    record.update(sweeps=ledger, reader=sha(Path(__file__)))
    return record


def check_stage(rows, geometry, cells, product):
    require(len(rows) == len(geometry), "missing ledger")
    for row, geom in zip(rows, geometry, strict=True):
        require(set(row) == set(INDEX + METRICS + ("digest",)) and
                all(type(row[k]) is int and row[k] >= 0 for k in INDEX) and
                all(type(row[k]) in (int, float) and math.isfinite(row[k]) and row[k] >= 0
                    for k in METRICS) and re.fullmatch("[0-9a-f]{64}", row["digest"]), "invalid row")
        require((row["rank"], row["cells"], row["start"]) ==
                (geom["rank"], geom["cells"], geom["faces"]), "sweep placement")
        require(max(row["start"], row["end"]) <= row["incident"] <= row["start"]+row["end"]
                and row["born"]+row["lost"] <= row["written"] <= row["incident"]
                and (row["cells"] == 0) == (row["incident"] == 0)
                and row["unequal"] <= row["written"], "face inventory")
        require(row["condition"] >= 1 and row["condition_error"] <= 1e-10
                and row["uniform"] <= 1.01e-12
                and max(row[k] for k in ("gcl", "correction", "exchange", "increment")) <= 1e-12
                and (cells > 128 or not row["unequal"]), "volume or reference error")
    result = {k: sum(q[k] for q in rows) for k in ("written", "born", "lost", "unequal")}
    result.update({k: max(q[k] for q in rows) for k in METRICS})
    result["digest"] = format(reduce(xor, (int(r["digest"], 16) for r in rows)), "064x")
    require(all(all(row[k] == rows[0][k] for k in GLOBAL) for row in rows), "scalar disagreement")
    written = result["written"]
    require(written-result["born"] == geometry[0]["total"]
            and written <= sum(r["incident"] for r in rows) <= 2*written
            and written-result["lost"] <= sum(r["end"] for r in rows)
            <= 2*(written-result["lost"]), "canonical ownership")
    if product and cells != 64:
        require(result["born"] == result["lost"] == 0, "product changed topology")
    elif cells >= 512:
        require(result["born"] and result["lost"], "missing changing contacts")
    return result


def verify(record, previous):
    require(record["source"] == SOURCE and record["case"] in CASES, "campaign")
    kind, n, p, w = record["case"].split()
    n, p, w = int(n)**3, int(p), int(w)
    rows, rates = record["rows"], record["rates"]
    require(len(rows) == len(rates) == p and len({(r["node"], cpu) for r in rows
            for cpu in r["cpus"]}) == p*w and sum(r["cells"] for r in rows) == n, "ownership")
    require(len({r["total"] for r in rows}) == 1, "full geometry count")
    for i, (row, rate) in enumerate(zip(rows, rates, strict=True)):
        require(row["rank"] == rate["rank"] == i and row["node"] == 2*i//p
                and len(row["cpus"]) == w and row["ns"] > 0 and row["control_ns"] > 0
                and row["cells"] in (n//p, -(-n//p)), "rank or binding")
        require(rate["cells"] == row["cells"] and rate["faces"] == row["faces"]
                and 0 <= rate["imports"] <= n-row["cells"] and rate["validation"] == 32*(p-1)
                and rate["payload"] == 72*rate["imports"] and
                all(0 <= rate[k] <= 2e-12 for k in ("volume", "cell", "face")), "rates")
    if record["case"] in DIRECT_CASES:
        ref, = (r for r in previous["records"] if r["case"] == record["case"])
        require(record["collector"] == ref["collector"] and record["verifier"] == ref["verifier"]
                and rates == ref["rates"] and all(r[k] == s[k]
                for r, s in zip(rows, ref["rows"], strict=True) for k in FIELDS if not k.endswith("ns")),
                "earlier motion regression")
    stages = record["sweeps"]
    require(set(stages) == set(STAGES), "stages")
    result = {s: check_stage(stages[s], rows, n, kind == "product") for s in STAGES}
    require(all(a[k] == b[k] for a, b in zip(stages["euler"], stages["heun"], strict=True)
                for k in INDEX[:-1]), "changed stage inventory")
    return result


def summarize(records, previous):
    require(sorted(r["case"] for r in records) == sorted(CASES), "matrix")
    require(len({r["job"] for r in records}) == len(CASES)
            and len({(r["binary"], r["reader"], r["collector"], r["verifier"])
                     for r in records}) == 1, "provenance")
    common = {}
    for record in records:
        outcome = verify(record, previous)
        key = " ".join(record["case"].split()[:2])
        require(common.setdefault(key, outcome) == outcome, "rank or thread dependence")
    return common


if __name__ == "__main__":
    path = Path(sys.argv[1])
    record = scan(path, sys.argv[2], *map(int, sys.argv[3:]))
    prior = Path("previous.json")
    require(sha(prior) == REFERENCE, "reference archive")
    print(verify(record, json.loads(prior.read_bytes())))
    (path/"record.json").write_text(json.dumps(record, allow_nan=False)+"\n")
