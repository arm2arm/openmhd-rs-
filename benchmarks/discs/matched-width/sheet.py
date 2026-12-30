"""Audit copies of the seeded sheet histories without importing the production judge."""

import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import sys

BASE = "t steps halved pressure q reynolds gravity viscous kinetic potential cooled rho_min rho_max p_min open seconds"
FAST = BASE.replace("kinetic potential cooled", "maxwell kinetic magnetic potential cooled ohmic").replace(
    "open seconds", "open divergence seconds")
GRID = [(g, t) for g in ("2", "53") for t in (10, 20, 50) if (g, t) != ("53", 10)]
REQUIRED = [f"{g}-{t}-{n}-1" for g, t in GRID for n in (256, 512)]
OPTIONAL = ["2-20-256-2", "2-20-256-3", "53-10-256-1"]


def read(raw, fast):
    head, *lines = csv.reader(io.StringIO(raw.decode("ascii")), delimiter="\t")
    if head != (FAST if fast else BASE).split() or not lines:
        raise ValueError("header or rows missing")
    rows = []
    for i, line in enumerate(lines):
        r = dict(zip(head, map(float, line)))
        if (len(line) != len(head) or not all(map(math.isfinite, r.values())) or r["t"] != i / 4
                or i > 2400 or min(r[k] for k in ("pressure", "q", "rho_min", "p_min")) <= 0
                or any(r.get(k, 0) != 0 for k in ("maxwell", "magnetic", "ohmic", "divergence"))
                or any(r[k] < 0 or r[k] % 1 for k in ("steps", "halved"))
                or r["open"] < 0 or r["rho_max"] < r["rho_min"]
                or (i and (r["steps"] <= rows[-1]["steps"] or r["halved"] < rows[-1]["halved"]))):
            raise ValueError(f"invalid row {i}, time {r.get('t')}")
        rows.append(r)
    return rows


def replay(old, new):
    # Compare numbers as printed, including the last digit. ±0 are equal.
    differences = {}
    for a, b in zip(old, new):
        for k in BASE.split():
            if k not in ("seconds", "cooled", "open") and a[k] != b[k]:
                v = differences.setdefault(k, dict(first=[a["t"], a[k], b[k]], count=0, maximum=0))
                v["count"] += 1
                v["maximum"] = max(v["maximum"], abs(a[k] - b[k]))
    return dict(compared=min(len(old), len(new)), needed=len(old), differences=differences,
                passed=len(new) >= len(old) and not differences)


def interval(rows, gamma, tau, first, last):
    if rows[-1]["t"] < last:
        return None
    h = rows[4*first:4*last+1]
    duration = last - first

    def mean(k):
        return math.fsum(a[k] + b[k] for a, b in zip(h, h[1:])) / (8 * duration)

    stress = math.fsum(mean(k) for k in ("reynolds", "gravity", "viscous"))
    alpha = 2 * stress / (3 * gamma * mean("pressure"))
    target = 4 / (9 * gamma * (gamma - 1) * tau)
    lost = h[-1]["cooled"] - h[0]["cooled"]
    if lost <= 0:
        raise ValueError("nonpositive cooling")

    def energy(r):
        return r["pressure"] / (gamma - 1) + r["kinetic"] + r["potential"]

    stored = (energy(h[-1]) - energy(h[0])) / lost
    gap = 1.5 * duration * stress / lost - 1 - stored
    return dict(alpha=alpha, target=target, q=mean("q"), stored=stored, gap=gap,
                gap_ok=abs(gap) <= 0.1, densest=max(r["rho_max"] for r in h))


def measure(name, rows):
    g, t, _, _ = name.split("-")
    gamma, tau = {"2": 2.0, "53": 5/3}[g], int(t)
    quarters = [interval(rows, gamma, tau, i, i+100) for i in range(200, 600, 100)]
    whole = interval(rows, gamma, tau, 200, 600)
    opened = max(r["open"] for r in rows)
    repeated = rows[-1]["halved"] / rows[-1]["steps"] if rows[-1]["steps"] else None
    checks = dict(complete=bool(whole))
    if whole:
        checks.update(gap=whole["gap_ok"], quarters=all(p["gap_ok"] for p in quarters),
                      stored=abs(whole["stored"]) <= 0.1, alpha=abs(whole["alpha"]/whole["target"]-1) <= 0.1,
                      budgets=opened <= 1e-10, repeated=repeated <= 0.05)
    return dict(end=rows[-1]["t"], opened=opened, repeated=repeated, whole=whole,
                quarters=quarters, checks=checks if name in REQUIRED else None)


def matrix(runs):
    q = {name: runs[name]["whole"]["q"] for name in REQUIRED if name in runs and runs[name].get("whole")}
    limits = {}
    for n in (256, 512):
        low, high = (q.get(f"2-{t}-{n}-1") for t in (10, 50))
        limits[f"2-10-{n}"] = None if low is None else 1.7 <= low <= 2.3
        for g in ("2", "53"):
            v = q.get(f"{g}-50-{n}-1")
            limits[f"{g}-50-{n}"] = None if v is None else 2.55 <= v <= 3.45
            v = q.get(f"{g}-20-{n}-1")
            limits[f"{g}-20-{n}"] = None if None in (v, low, high) else low <= v <= high
    for g, t in GRID:
        a, b = [q.get(f"{g}-{t}-{n}-1") for n in (256, 512)]
        limits[f"{g}-{t} grids"] = None if None in (a, b) else abs(b/a - 1) <= 0.1
    return limits


def audit(folder):
    hashes, runs, overlap = {}, {}, {}

    def fetch(rev, name):
        key = f"{rev}/runs/{name}/history.tsv"
        path = folder / key
        raw = path.read_bytes() if path.exists() else gzip.decompress(Path(str(path)+".gz").read_bytes())
        hashes[key] = hashlib.sha256(raw).hexdigest()
        return read(raw, rev == "1705bdae")

    for name in REQUIRED + OPTIONAL:
        try:
            rows = fetch("533b933f", name)
            if "-512-" in name:
                fast = fetch("1705bdae", name)
                overlap[name] = replay(rows, fast)
                rows = fast
            runs[name] = measure(name, rows)
        except (ValueError, FileNotFoundError) as error:
            runs[name] = dict(invalid=str(error))
    limits = matrix(runs)
    passed = (all(limits.values()) and all(all(runs[n]["checks"].values()) for n in REQUIRED)
              and all(p["passed"] for p in overlap.values()))
    return dict(hydro_eligible=passed, pairs=limits, runs=runs, replay=overlap, sha256=hashes)


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1])), indent=2, allow_nan=False, sort_keys=True))
