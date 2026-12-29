#!/usr/bin/env python3
"""Replay the eight finer 16³ clocks and locate heat changes in both clock ladders."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path

import check_common as c
import refinement as r


ARCHIVE = Path(__file__).resolve().parent / "refinement"
LINUX = "45a6c34fcf50947db4cfa331c4c6a2c35693f4ed5a93a99a423989a6afd79199"
N = 16
CLOCKS = (1536, 3072, 6144, 12288)
OLD = r.CLOCKS
NEW = {r.key(p, N, t): (p, t) for p in r.POLICIES for t in CLOCKS}
PRIOR = {r.key(p, N, t): (p, t) for p in r.POLICIES for t in OLD}
SHARED = sorted(NEW.keys() & PRIOR.keys())
FRACTIONS = ("fraction_thermal", "deficit_fraction", "excess_fraction")


def read_archive(path):
    raw = path.read_bytes()
    c.require(sha256(raw).hexdigest() == LINUX, "changed Linux refinement audit")
    return json.loads(raw)


def inventory(directory, archive, pins):
    expected = {f"{name}.{ext}" for name in NEW for ext in ("csv", "visc")}
    observed = {path.name for path in directory.iterdir() if path.suffix in (".csv", ".visc")}
    c.require(observed == expected, f"wrong file inventory: {sorted(observed ^ expected)}")
    for name in PRIOR:
        for ext, key in (("csv", "csv_sha256"), ("visc", "ledger_sha256")):
            filename = f"{name}.{ext}"
            c.require(c.digest(archive / filename) == pins[name][key], f"changed archive: {filename}")
    for name in SHARED:
        r.identical(directory, archive, name, pins[name])


def intervals(text, policy, clock):
    c.require(clock in OLD+CLOCKS and policy in r.POLICIES, "unexpected clock or reconstruction")
    steps = c.parse(text, policy, "scaled", N, clock, stop=clock//192)
    c.require(float(text.partition("\n")[0].split()[-1]) == r.portable_k0(), "portable K0")
    c.check([steps[-1]["STEP"][1]], [r.END], "common endpoint")
    return steps


def breakdown(steps, report):
    """Sum signed energy changes per fixed x plane, in code units before normalization.

    The common replay verifies each PLANE bound against its power bracket.
    Recompute the deficit and actual heat from the conserved states here.
    """
    initial = report["initial_thermal"]
    c.require(steps and 0 < initial < math.inf, "empty history or invalid initial thermal energy")
    c.require(all(len(s[k]) == N for s in steps for k in ("BEFORE", "AFTER", "PLANE")),
              "incomplete plane history")
    totals, planes = [], []
    for i in range(N):
        gains, deficits = [], []
        for step in steps:
            heat = c.thermal(step["BEFORE"][i])
            gains.append(c.thermal(step["AFTER"][i])-heat)
            deficits.append(max(step["PLANE"][i][0]-heat, 0.))
        excess = math.fsum(g-d for g, d in zip(gains, deficits))
        terms = (math.fsum(gains), math.fsum(deficits), excess)
        totals.append(terms)
        fractions = {k: v/initial for k, v in zip(FRACTIONS, terms)}
        planes.append(dict(plane=i, deficit_steps=sum(d > 0 for d in deficits), **fractions))
    target = [report[k] for k in ("dissipated", "required_heat", "excess_heat")]
    c.check([math.fsum(col) for col in zip(*totals)], target, "plane totals")
    recorded = [p for step in steps for p in step["PLANE"]]
    c.check([math.fsum(p[6] for p in recorded), math.fsum(p[2] for p in recorded),
             math.fsum(p[6]-p[2] for p in recorded)], target, "recorded plane totals")
    return planes


def review(directory, policy, clock, reference):
    name = r.key(policy, N, clock)
    csv_path, record = [directory / f"{name}.{ext}" for ext in ("csv", "visc")]
    steps = intervals(record.read_text(), policy, clock)
    data = c.rows(csv_path, len(steps))
    expected = r.BASE + r.WORK + [f"{k}_{i}" for i in range(N) for k in r.PROFILE]
    c.require(list(data[0]) == expected, f"{name}: CSV header")
    c.require(data[0]["tau"] == 0 and all(data[0][k] == 0 for k in r.WORK), "nonzero initial work")
    c.check([data[-1]["a"]], [r.END], "CSV common endpoint")
    gas, dm, _ = reference
    r.seed(steps[0], gas, dm)
    report, _ = c.review_steps(csv_path, record, "scaled", N, steps, data,
                               verify_bounds=r.verified_bounds)
    rows = report.pop("steps")
    report.update(clock=clock, steps=len(rows), minimum_k_all=min(v["minimum_k"] for v in rows),
                  minimum_thermal_ratio=min(v["thermal_ratio"] for v in rows),
                  maximum_cfl=max(v["cfl"] for v in rows),
                  deficit_fraction=report["required_heat"]/report["initial_thermal"],
                  planes=breakdown(steps, report))
    return report


def change(left, right):
    """Finer clock minus coarser clock. Keep signed changes even when they cancel."""
    c.check([left["a"]], [right["a"]], "different epochs")
    c.require(right["clock"] == 2*left["clock"], "nonadjacent clocks")
    for row in (left, right):
        c.require([p["plane"] for p in row["planes"]] == list(range(N)), "wrong plane order")
    delta = {k: right[k]-left[k] for k in FRACTIONS}
    planes = [dict(plane=i, **{k: b[k]-a[k] for k in FRACTIONS})
              for i, (a, b) in enumerate(zip(left["planes"], right["planes"]))]
    u0 = right["initial_thermal"]
    c.check([math.fsum(p[k] for p in planes)*u0 for k in FRACTIONS],
            [delta[k]*u0 for k in FRACTIONS], "plane changes")
    rank = sorted(range(N), key=lambda i: -abs(planes[i]["fraction_thermal"]))
    return dict(coarse=left["clock"], fine=right["clock"], **delta, planes=planes,
                by_absolute_heat=rank)


def ladder(cases, policy, clocks):
    histories = [cases[r.key(policy, N, t)] for t in clocks]
    adjacent = [change(a, b) for a, b in zip(histories, histories[1:])]
    clock = r.decreasing([abs(diff["fraction_thermal"]) for diff in adjacent])
    physical = all(row["physical_pass"] for row in histories)
    return dict(clocks=clocks, fraction_thermal=[row["fraction_thermal"] for row in histories],
                adjacent=adjacent, absolute_changes=clock["values"],
                successive_decreases=clock["successive_decreases"], physical_pass=physical,
                clock_pass=clock["passed"], passed=physical and clock["passed"])


def audit(directory):
    linux = read_archive(ARCHIVE / "linux-audit.txt")
    inventory(directory, ARCHIVE, linux["cases"])
    reference = r.smooth(N)
    # The two shared histories are byte-identical. Reduce each only once.
    cases = {name: review(directory if name in NEW else ARCHIVE, policy, clock, reference)
             for name, (policy, clock) in {**PRIOR, **NEW}.items()}
    previous = {p: ladder(cases, p, OLD) for p in r.POLICIES}
    for policy, old in previous.items():
        pinned = linux["policies"][policy]["clock_absolute_differences"][str(N)]
        c.require(old["clock_pass"] == pinned["passed"], "changed historical verdict")
        c.check(old["fraction_thermal"], pinned["fraction_thermal"], "historical heat fractions")
    policies = {p: ladder(cases, p, CLOCKS) for p in r.POLICIES}
    physical = all(p["physical_pass"] for p in policies.values())
    clock = all(p["clock_pass"] for p in policies.values())
    return dict(schema="c2-common-viscosity-time-tail-v1", a=r.END, side=N, softening=1/16,
                k0=r.portable_k0(), linux_audit_sha256=LINUX, byte_identical=SHARED,
                accounting_pass=True, physical_pass=physical, clock_pass=clock, passed=physical and clock,
                policies=policies, previous=previous, cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    result = audit(parser.parse_args().directory)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(int(not result["passed"]))
