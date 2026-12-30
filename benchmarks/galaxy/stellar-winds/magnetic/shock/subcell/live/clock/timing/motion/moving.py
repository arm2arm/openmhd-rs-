"""Reproduce the moving-face pressure-work and endpoint sensitivity checks."""
import argparse
import csv
from math import fsum
from pathlib import Path
from statistics import mean

from motion import METHODS, SEEDS, prior, receipts, require
import crossing_time as previous
from handoff import pick
from mass import check, content, digest, numbers, read
from snapshots import V

RULES = previous.RULES
EXTRA = ("MOTION ", "MOVED ")
COUNTS = ("opening", "closing", "paired", "supported", "active", "roots", "absent")
WORK = tuple(f"{k}_{n}" for n in (16, 32) for k in ("reference", *RULES)) + ("gap",)


def controls(rows):
    for method in METHODS:
        lines = rows[method + "-audit"].splitlines()
        plain, traced = (digest(iter([next(l for l in lines if l.startswith(tag+" "))]), tag)
                         for tag in ("PLAIN", "TRACED"))
        require(plain == traced, "changed tracked restart")
        a, b = [i for i, row in enumerate(lines) if row.startswith("TRACK 0 0 ")]
        end = next(i for i, row in enumerate(lines) if row.startswith("PLAIN "))
        baseline, replay = lines[a:b], lines[b:end]
        require(baseline == [q for q in replay if not q.startswith("MOTION ")],
                "changed tracked control history")
        steps = sum(q.startswith("STEP ") for q in baseline)
        indices = [int(q.split()[1]) for q in replay if q.startswith("MOTION ")]
        require(steps and indices == list(range(steps)), "missing moving sample")


def parse(method, seed, text, jump):
    tag = f"{method}-{seed}"
    archived = prior.packet("profiles", tag, dict(prior.commands("profiles"))[tag])
    raw = "\n".join(line for line in text.splitlines() if not line.startswith(EXTRA))
    require(previous.partition.standard(raw) == previous.partition.standard(archived),
            "different gas history " + tag)
    run, frozen, _, _ = previous.parse(method, seed, raw, jump)
    lines = iter(line for line in content(text) if line.startswith(EXTRA))
    cut = next(k for k, s in enumerate(run.steps) if s["travel"] >= 2.)
    steps, changes = [], {}
    for i, step in enumerate(run.steps):
        row = read(lines, "MOTION", 18)
        index, opening, closing, paired, supported, active, roots, absent = map(int, row[:8])
        require(index == i and min(opening, closing) >= paired >= supported >= active >= 0
                and roots >= 0 and absent >= 0, "moving face counts")
        residual, *work = numbers(row[8:])
        check(run.worst, "motion", residual)
        require(min(work) >= 0., "negative error")
        for a, b in zip(work[:4], work[4:8]):
            require(abs(a-b) <= work[8]+1e-12, "inconsistent work references")
        steps.append(dict(step=i, t=step["t"], dt=step["dt"], travel=step["travel"],
                          used=i <= cut, residual=residual,
                          opening=opening, closing=closing, paired=paired, supported=supported,
                          active=active, roots=roots, absent=absent, **dict(zip(WORK, work))))
        if i == cut:
            for _ in range(512):
                label, *values = read(lines, "MOVED", 15)
                label = int(label)
                require(label in run.cells and label not in changes, "label mismatch")
                values = [q/V for q in numbers(values)]
                changes[label] = dict(unchanged=[0.]*7, whole=values[:7], split=values[7:])
                for term in changes[label].values():
                    check(run.worst, "motion energy", term[4] - term[5] - term[6])
    require(next(lines, None) is None and len(changes) == 512, "incomplete records")
    used = steps[:cut+1]
    require(sum(s["roots"] for s in used), "no predicted crossing")
    budget = {k: fsum(s[k] for s in used) for k in WORK}
    budget.update({k: sum(s[k] for s in used) for k in COUNTS})
    return run, frozen, changes, steps, budget


def verify():
    stationary = previous.verify()
    require(len(stationary["screens"]) == 12 and all(q["passed"] for q in stationary["screens"]),
            "stationary preflight changed")
    packets = receipts()
    controls(packets["controls"])
    jump = previous.controls({tag: prior.packet("controls", tag, cmd)
                              for tag, cmd in prior.commands("controls")})
    data = {k: [] for k in ("cases", "steps", "work", "work_changes", "terms", "cells",
                            "endpoints", "screens", "contrasts", "stationary")}
    for method in METHODS:
        for seed in SEEDS:
            case = dict(method=method, seed=seed)
            run, frozen, changes, steps, work = parse(method, seed, packets["profiles"][f"{method}-{seed}"], jump)
            previous.compare(data, case, run, changes, frozen)
            data["steps"].extend(dict(case, **s) for s in steps)
            data["work"].append(dict(case, **work))
            for a, b in (("unchanged", "whole"), ("unchanged", "split"), ("whole", "split")):
                record = dict(case, before=a, after=b)
                for n in (16, 32):
                    old, new = work[f"{a}_{n}"], work[f"{b}_{n}"]
                    record[f"change_{n}"] = new-old
                    record[f"reduction_{n}"] = 1.-new/old if old else None
                record["reversal"] = record["change_16"]*record["change_32"] < 0.
                data["work_changes"].append(record)
            data["cases"].append(dict(case, steps=len(run.steps), **run.worst))
            data["contrasts"].extend(r for r in previous.contrasts(data, case)
                                     if r["target"] != "frozen")
            for rule in RULES:
                old, = pick(stationary["endpoints"], **case, group="central", rule=rule)
                new, = pick(data["endpoints"], **case, group="central", rule=rule)
                for k in ("density_mae", "pressure_mae", "entropy_mae"):
                    change = None if old["invalid"] or new["invalid"] else new[k]-old[k]
                    if rule == "unchanged":
                        check({}, "same endpoint", change)
                    data["stationary"].append(dict(case, rule=rule, metric=k, before=old.get(k),
                                                   after=new.get(k), change=change))
    # A moving correction targets the whole integration remainder.
    data["terms"] = [q for q in data["terms"]
                     if q["target"] == "integration" and q["rule"] in RULES]
    return data


def report(data):
    print("Matching steps", sum(r["steps"] for r in data["cases"]))
    print("Used for comparison", sum(r["used"] for r in data["steps"]))
    print("Work ordering reversals", sum(r["reversal"] for r in data["work_changes"]))
    for key in COUNTS:
        print(key, sum(r[key] for r in data["work"]))
    for k in ("motion", "motion energy", "entropy", "other entropy"):
        print("max", k, max(r[k] for r in data["cases"]))
    print("invalid projections", sum(r["invalid"] for r in data["endpoints"]))
    for method in METHODS:
        rows = pick(data["work"], method=method)
        print(method, "work 16/32", *(f"{mean(q[k] for q in rows):+.8f}" for k in WORK))
        for row in rows:
            print("  work", row["seed"], *(f"{row[k]:+.8f}" for k in WORK))
        for row in pick(data["work_changes"], method=method):
            if max(row["change_16"], row["change_32"]) > 0.:
                print("  Work increase", row)
        for rule in RULES:
            print(method, rule)
            group = pick(data["terms"], method=method, rule=rule)
            print("  integration", *(f"{mean(q[k] for q in group):+.8f}"
                                    for k in ("density", "pressure", "density_mae", "pressure_mae")))
            for band in ("central", "others"):
                group = pick(data["endpoints"], method=method, rule=rule, group=band)
                if not any(q["invalid"] for q in group):
                    print(" ", band, *(f"{mean(q[k] for q in group):+.8f}"
                                       for k in ("density", "pressure", "density_mae",
                                                 "pressure_mae", "entropy_mae")))
            for q in pick(data["screens"], method=method, rule=rule):
                print(" ", q["seed"], q["reduction"], q["penalty"], q["passed"])
    for row in data["contrasts"]:
        if row["reduction"] is not None and row["reduction"] < 0:
            print("Increase", row["method"], row["seed"], row["target"], row["metric"],
                  row["before"], row["after"], f'{-100*row["reduction"]:.3f}%')
    for row in data["stationary"]:
        if row["change"] is not None and row["change"] > 0:
            print("Above stationary", row["method"], row["seed"], row["rule"],
                  row["metric"], row["change"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path)
    folder = parser.parse_args().csv
    data = verify()
    report(data)
    if folder:
        folder.mkdir(exist_ok=True, parents=True)
        for key, rows in data.items():
            with (folder / (key + ".csv")).open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=dict.fromkeys(k for r in rows for k in r))
                writer.writeheader()
                writer.writerows(rows)
