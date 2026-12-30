#!/usr/bin/env python3
"""Check the recovered histories and separate opening and work effects."""
from collections import Counter
import gzip
import json
import math
import sys

from crossed import HERE, LIMIT, MODES, require, split

BASE = HERE.parent
sys.path.insert(0, str(BASE))
import compare_stencil as prior
from compare_stencil import digest, packet, read

SOURCE = "3624d315ef053dea0a1d11fa87c7e233c7fa0540"
MANIFEST = "85e3c5bac04ea7503c11d892673001df87638dae36c041106759e43936403a32"


def evidence():
    expected = gzip.decompress((BASE / "paired.json.gz").read_bytes())
    packet(read(BASE / "paired.json"), expected, "1Gi")
    control = prior.review(16)
    require(control["passed"] and control == json.loads(expected), "parent study")
    require(digest(HERE / "runs.json") == MANIFEST, "history manifest")
    tests, runs = (read(HERE / name) for name in ("controls.json", "runs.json"))
    require(tests["source"] == runs["source"] == SOURCE, "reader source")
    tests, runs = tests["controls"], runs["runs"]
    scripts = {f: digest(HERE / f) for f in ("crossed.py", "test_crossed.py")}
    require(len(tests) == 4 and runs.keys() == prior.inventory(8).keys(), "inventory")
    receipts = tests + list(runs.values())
    require(len({t["name"] for t in receipts}) == len(receipts)
            and len({t["image_sha256"] for t in receipts}) == 1, "workflows")
    for test, name in zip(tests, ("radius", "interval", "missing", "coupling")):
        packet(test, test["progress"].encode(), "1Gi")
        require(test["inputs"] == scripts and test["args"] == [
            "timeout", "120", "python3", "-B", "-m", "unittest", "-v",
            "test_crossed.Crossed.test_" + name] and "Ran 1 test" in test["progress"]
            and test["progress"].strip().endswith("OK"), "reader test")
    original = read(BASE / "runs-8.json")["runs"]
    for key, job in runs.items():
        raw = gzip.decompress((HERE / "rows" / (key + ".json.gz")).read_bytes())
        packet(job, raw, "2Gi")
        saved = BASE / "rows" / (key + ".json.gz")
        measured = json.loads(gzip.decompress(saved.read_bytes()))
        logs = {"record.faces": measured["sha256"], "work.txt": measured["work_sha256"],
                "solver.txt": measured["stdout_sha256"]}
        require(job["files"] == {**prior.inputs(), **logs, "previous.gz": digest(saved),
                                 "crossed.py": scripts["crossed.py"]}
                and job["archive"] == original[key]["name"] and list(job["inputs"]) == ["packet.tar"]
                and job["args"] == ["timeout", "600", "bash", "-ec",
                                    "tar xf packet.tar && python3 -B crossed.py " + key], "inputs")
        row = json.loads(raw)
        require(key == row["key"] and row["initial"] == control["cases"][key]["initial"]
                and len(row["rows"]) == 32, "trace")
        mode = key.split("-", 1)[0]
        for pair, step in zip(row["rows"], measured["steps"]):
            diag = pair[mode]
            require(set(pair) == set(MODES) and abs(diag["need"]-step["need"]) < LIMIT
                    and abs(diag["capacity"]-step["capacity"]) < LIMIT
                    and abs(diag["actual_error"]-step["actual_closing"]) < LIMIT
                    and abs(diag["opening_error"]-step["actual_opening"]) < LIMIT,
                    "measured diagonal")
        yield key, row["rows"]


def describe(rows):
    full = [r for r in rows if r["minimum"] is not None]
    for r in full:
        require(r["work_error"] < LIMIT and abs(
            (math.sqrt(r["required_norm"])-math.sqrt(r["centered_norm"]))**2-r["minimum"]
        ) < LIMIT, "norm bound")
        if r["achieved"]:
            require(r["need"] > LIMIT and r["margin"] > LIMIT and r["violation"] < LIMIT,
                    "witness")
    return dict(counts=dict(Counter(r["reason"] for r in rows)),
                total_gap=math.fsum(r["centered_gap"] for r in rows),
                gap_range=[op(r["centered_gap"] for r in rows) for op in (min, max)],
                reversed=sum(r["reversed"] for r in rows),
                min_margin=min(r["margin"] for r in rows), min_need=min(r["need"] for r in rows),
                active=sum(r["active"] for r in full),
                max_violation=max((r["violation"] for r in full), default=None),
                max_residual=max((r["work_error"] for r in full), default=None))


def compare(h, s):
    hh, hs, sh, ss = ([r[mode] for r in ledger] for ledger in (h, s) for mode in MODES)
    matrix = dict(hh=hh, hs=hs, sh=sh, ss=ss)
    def effects(count):
        def total(rows, label="minimum"):
            return math.fsum(r[label] for r in rows[:count])
        if any(r["minimum"] is None for rows in matrix.values() for r in rows[:count]):
            return None
        result = split(*(total(rows) for rows in matrix.values()),
                       total(hh, "actual_error"), total(ss, "actual_error"))
        result["bound_fraction"] = {
            k: result[k]/result[actual] if result[actual] > 0 else None
            for k, actual in (("hh", "old"), ("ss", "new"))
        }
        result["shares"] = {
            k: result[k]/result["change"] if abs(result["change"]) > LIMIT else None
            for k in ("opening", "transport", "excess")
        }
        return result
    def same_ledger(left, right):
        differences = [b["minimum"]-a["minimum"] for a, b in zip(left, right)
                       if a["minimum"] is not None and b["minimum"] is not None]
        return dict(count=len(differences), larger=sum(x > 0 for x in differences),
                    smallest=min(differences, default=None), largest=max(differences, default=None))
    return dict(first=effects(1), total=effects(len(h)),
                opening_change=dict(h=same_ledger(hh, hs), s=same_ledger(sh, ss)),
                checks={name: describe(rows) for name, rows in matrix.items()})


def review():
    rows = dict(evidence())
    cases = {key[5:]: compare(value, rows["stencil-"+key[5:]])
             for key, value in rows.items() if key.startswith("live-")}
    return dict(complete=len(cases) == 4, cases=cases)


if __name__ == "__main__":
    print(json.dumps(review(), sort_keys=True, indent=2, allow_nan=False))
