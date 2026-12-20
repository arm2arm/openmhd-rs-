"""Replay the six paired 32³ stationary-mesh timings from 20 December."""
import gzip
import hashlib
import itertools
import json
from pathlib import Path
from statistics import median

ARCHIVE = (Path(__file__).resolve().parents[4] /
           "tests/reference/m4_stationary_drift/fa6fc9188f/profiles.json.gz")
DIGEST = "efdc4961ebc24ecf9c5a72c7bf84d1e38a771393c05e7f222fdddbcdb27655e9"
# Independent trace anchors from the earlier crossed-field experiment.
MIXED = "3aa6fefc44f37539b008a6294c7e1e6588fe5adf09d0b2174d67ca33621c4fa0"
EQUAL = "3001fb50cbc1ec9f42b9634b28259d3cd42d50c851cd9d60bce52a8fd5d092d6"
COLUMNS = ("advance_ns opening_ns geometry_ns tessellation_ns prediction_ns "
           "rates_ns correction_ns path_proof_ns quadratic_fits linear_fits "
           "cells workers").split()


def read_archive(path=ARCHIVE):
    raw = gzip.decompress(path.read_bytes())
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("unrecognized timing archive")
    return json.loads(raw)


def measure(tag, sample, previous):
    start, end = sample["from_ns"], sample["to_ns"]
    if not (previous <= start < end) or (previous == 0 and start != 0):
        raise ValueError("overlapping or unordered samples")
    equal = tag == "C"
    rows = sample["ticks"]
    if sample["trace_sha256"] != (EQUAL if equal else MIXED):
        raise ValueError("trace changed")
    if len(rows) != (32 if equal else 64):
        raise ValueError("wrong tick count")
    for row in rows:
        if len(row) != len(COLUMNS) or any(type(x) is not int or x < 0 for x in row):
            raise ValueError("invalid tick counters")
        # Synchronous Heun reports only the external advance timer.
        if equal:
            if any(row[1:]):
                raise ValueError("unexpected synchronous detail")
        else:
            fits = 32**3 if tag == "A" else 0
            if row[-4:] != [fits, fits, 32**3, 8]:
                raise ValueError("wrong fit count, cell count or worker count")
            if not (row[3] <= row[2] <= row[0]) or (tag == "B" and row[3]):
                raise ValueError("inconsistent geometry times")
        if not row[0]:
            raise ValueError("missing advance timer")
    totals = dict(zip(COLUMNS, map(sum, zip(*rows))))
    totals["elapsed_ns"] = end - start
    if totals["advance_ns"] > totals["elapsed_ns"]:
        raise ValueError("advance exceeds elapsed time")
    return totals


def summarize(data):
    orders = data["orders"]
    if set(orders) != {"".join(p) for p in itertools.permutations("ABC")}:
        raise ValueError("missing execution order")
    if data["columns"] != COLUMNS or len({o["job"] for o in orders.values()}) != 6:
        raise ValueError("unexpected counter schema or duplicate job")
    results = {}
    for order, record in sorted(orders.items()):
        if record["workers"] != 8 or set(record["samples"]) != set("ABC"):
            raise ValueError("incomplete allocation")
        previous = 0
        totals = {}
        for tag in order:
            sample = record["samples"][tag]
            totals[tag] = measure(tag, sample, previous)
            previous = sample["to_ns"]
        a, b, c = (totals[tag]["elapsed_ns"] for tag in "ABC")
        results[order] = dict(totals, speedup=a / b, relative=b / c)
    return results


def table(results):
    yield "| Order | A (s) | B (s) | C (s) | A/B | B/C |"
    yield "| --- | ---: | ---: | ---: | ---: | ---: |"
    values = []
    for order, r in results.items():
        row = [r[t]["elapsed_ns"] / 1e9 for t in "ABC"] + [r["speedup"], r["relative"]]
        values.append(row)
        yield f"| {order} | " + " | ".join(f"{n:.3f}" for n in row) + " |"
    yield "| Median | " + " | ".join(f"{median(c):.3f}" for c in zip(*values)) + " |"


if __name__ == "__main__":
    runs = summarize(read_archive())
    print(*table(runs), sep="\n")
    for key in ["advance_ns", "geometry_ns", "tessellation_ns", "quadratic_fits", "linear_fits"]:
        print(key, {tag: median(r[tag][key] for r in runs.values()) for tag in "AB"})
