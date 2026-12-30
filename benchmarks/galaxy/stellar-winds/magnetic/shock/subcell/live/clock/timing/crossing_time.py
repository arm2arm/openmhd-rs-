"""Audit predicted crossing times on measured trajectories, without feedback."""
import argparse
import csv
from math import fsum, isfinite, log
from pathlib import Path
from statistics import mean

from timing import METHODS, SEEDS, prior, receipts, require
import outcome
import partition
from handoff import pick
from mass import check, content, digest, numbers, read
from snapshots import COLUMNS, GAMMA, V

RULES = ("unchanged", "whole", "split")
ORACLE = "exact_time"
EXTRA = ("CROSS ", "SHIFT ")
FIELDS = ("density", "pressure")


def controls(rows):
    jump = partition.controls(rows)
    for method in METHODS:
        lines = rows[method + "-audit"].splitlines()
        plain, traced = (digest(iter([next(l for l in lines if l.startswith(tag+" "))]), tag)
                         for tag in ("PLAIN", "TRACED"))
        require(plain == traced, "changed tracked restart")
        # The paired control prints both the baseline and measured histories.
        first, second = [i for i, row in enumerate(lines) if row.startswith("TRACK 0 0 ")]
        end = next(i for i, row in enumerate(lines) if row.startswith("PLAIN "))
        baseline, replay = lines[first:second], lines[second:end]
        require(baseline == [q for q in replay if not q.startswith("CROSS ")],
                "changed tracked control history")
        steps = sum(q.startswith("STEP ") for q in baseline)
        stages = [q.split()[1:3] for q in replay if q.startswith("CROSS ")]
        require(steps and stages == [[str(i), str(j)] for i in range(steps) for j in (0, 1)],
                "missing measured stage")
    return jump


def parse(method, seed, text, jump):
    tag = f"r1-{method}-{seed}"
    archived = prior.packet("profiles", tag, dict(prior.commands("profiles"))[tag])
    raw = "\n".join(line for line in text.splitlines() if not line.startswith(EXTRA))
    require(partition.standard(raw) == partition.standard(archived), "different gas history " + tag)
    base = outcome.original("quiet", seed, jump)
    run, terms = partition.decode(raw, method, seed, 1, jump, base)
    frozen = {r["label"]: tuple(r[k] for k in COLUMNS) for r in pick(terms, term="frozen")}
    lines = iter(line for line in content(text) if line.startswith(EXTRA))
    cut = next(k for k, s in enumerate(run.steps) if s["travel"] >= 2.)
    stages, changes = [], {}
    for i, step in enumerate(run.steps):
        for j in (0, 1):
            values = read(lines, "CROSS", 7)
            k, end, total, active, crossed, knots = map(int, values[:6])
            require((i, j) == (k, end) and total >= active > 0 and
                    0 <= crossed <= active and knots >= crossed, "bad face counts or order")
            worst, = numbers(values[6:])
            check(run.worst, "timing", worst)
            stages.append(dict(step=i, stage=j, total=total, support=active,
                               crossed=crossed, roots=knots, residual=worst,
                               time=step["t"] if j == 1 else step["t"]-step["dt"]))
        if i == cut:
            for _ in range(512):
                label, *values = read(lines, "SHIFT", 15)
                label = int(label)
                require(label in run.cells and label not in changes, "label mismatch")
                values = [q/V for q in numbers(values)]
                changes[label] = dict(unchanged=[0.]*7, whole=values[:7], split=values[7:])
                for row in changes[label].values():
                    check(run.worst, "timing energy", row[4] - row[5] - row[6])
    require(next(lines, None) is None and len(changes) == 512 and len(frozen) == 128,
            "incomplete records")
    require(any(q["crossed"] for q in stages), "no predicted crossing")
    return run, frozen, changes, stages


def projection(q, shift):
    # Rebuild the kinetic energy from the updated five integrals. The
    # diagnostic linear energy change is used only in the reference budget.
    mass, px, py, pz, energy = [v + V*d for v, d in zip(q["actual"][:5], shift[:5])]
    if not mass > 0.:
        return None
    internal = energy - (px*px + py*py + pz*pz) / (2.*mass)
    if not internal > 0.:
        return None
    rho = mass / q["exact"][0]
    pressure = internal / q["exact"][6]
    entropy = log(pressure) - GAMMA*log(rho)
    require(all(map(isfinite, (rho, pressure, entropy))), "nonfinite projection")
    return dict(density=rho-1., pressure=pressure-1., entropy=entropy)


def stats(rows, keys):
    result = {}
    for k in keys:
        result[k] = mean(q[k] for q in rows)
        result[k+"_mae"] = mean(abs(q[k]) for q in rows)
    return result


def compare(data, case, run, corrections, frozen):
    for rule in (*RULES, ORACLE):
        errors = {"frozen": [], "integration": []}
        projected = {"central": [], "others": []}
        for label, item in run.cells.items():
            q = item["points"]["TWO"]
            central = item["band"] == .5
            if rule == ORACLE and not central:
                continue
            shift = ([-x for x in frozen[label]] if rule == ORACLE else corrections[label][rule])
            if central:
                for part, original in (("frozen", frozen[label]), ("integration", q["terms"]["integration"])):
                    errors[part].append({k: (original[i] + shift[i])*V/q["exact"][i]
                                         for k, i in zip(FIELDS, (0, 6))})
            if rule == ORACLE:
                continue
            values = projection(q, shift)
            group = "central" if central else "others"
            if values is not None:
                projected[group].append(values)
            data["cells"].append(dict(case, rule=rule, group=group, label=label,
                                      valid=values is not None, **(values or {}),
                                      **{"delta_"+k: v for k, v in zip(COLUMNS, shift)}))
        for part, rows in errors.items():
            require(len(rows) == 128, "central budget size")
            data["terms"].append(dict(case, rule=rule, target=part, **stats(rows, FIELDS)))
        if rule == ORACLE:
            continue
        endpoint = {}
        for group, n in (("central", 128), ("others", 384)):
            missing = n - len(projected[group])
            values = stats(projected[group], (*FIELDS, "entropy")) if not missing else {}
            data["endpoints"].append(dict(case, rule=rule, group=group, invalid=missing, **values))
            endpoint[group] = values
        before, other = outcome.endpoint(run)
        if rule == "unchanged":
            check(run.worst, "entropy", endpoint["central"]["entropy_mae"] - before)
            check(run.worst, "other entropy", endpoint["others"]["entropy_mae"] - other)
        else:
            valid = all(endpoint.values())
            gain = 1.-endpoint["central"]["entropy_mae"]/before if valid else None
            penalty = endpoint["others"]["entropy_mae"]-other if valid else None
            data["screens"].append(dict(case, rule=rule, valid=valid, reduction=gain, penalty=penalty,
                                        passed=valid and gain >= .20 and penalty <= .005))


def contrasts(data, case):
    for table, field in (("terms", "target"), ("endpoints", "group")):
        for a, b in (("unchanged", "whole"), ("unchanged", "split"), ("whole", "split")):
            for baseline in pick(data[table], rule=a, **case):
                target = baseline[field]
                trial, = pick(data[table], rule=b, **{field: target}, **case)
                metrics = FIELDS if table == "terms" else (*FIELDS, "entropy")
                for name in metrics:
                    metric = name + "_mae"
                    old, new = baseline.get(metric), trial.get(metric)
                    yield dict(case, target=target, metric=metric, before=a, after=b, baseline=old,
                               trial=new, reduction=1.-new/old if old and new is not None else None)


def verify():
    previous = partition.verify()
    require(len(previous["screens"]) == 18 and all(q["passed"] for q in previous["screens"]),
            "clock prerequisite changed")
    rows = receipts()
    jump = controls(rows["controls"])
    data = {k: [] for k in ("cases", "stages", "terms", "cells", "endpoints", "screens", "contrasts")}
    for method in METHODS:
        for seed in SEEDS:
            case = dict(method=method, seed=seed)
            run, frozen, corrections, stages = parse(method, seed, rows["profiles"][f"{method}-{seed}"], jump)
            compare(data, case, run, corrections, frozen)
            data["stages"].extend(dict(case, **s) for s in stages)
            data["contrasts"].extend(contrasts(data, case))
            data["cases"].append(dict(case, steps=len(run.steps), **run.worst))
    return data


def report(data):
    print("Matching steps", sum(r["steps"] for r in data["cases"]))
    for key in ("total", "support", "crossed", "roots"):
        print(key, sum(r[key] for r in data["stages"]))
    for k in ("timing", "timing energy", "entropy", "other entropy"):
        print("max", k, max(r[k] for r in data["cases"]))
    print("invalid projections", sum(r["invalid"] for r in data["endpoints"]))
    for method in METHODS:
        for rule in (*RULES, ORACLE):
            print(method, rule)
            for target in ("frozen", "integration"):
                sample = pick(data["terms"], rule=rule, method=method, target=target)
                print(" ", target, *(f"{mean(q[k] for q in sample):+.8f}"
                                    for k in ("density", "pressure", "density_mae", "pressure_mae")))
            for group in ("central", "others"):
                sample = pick(data["endpoints"], method=method, rule=rule, group=group)
                if sample and not any(q["invalid"] for q in sample):
                    print(" ", group, *(f"{mean(q[k] for q in sample):+.8f}"
                                        for k in ("density", "pressure", "density_mae",
                                                  "pressure_mae", "entropy_mae")))
            for row in pick(data["screens"], method=method, rule=rule):
                print(" ", row["seed"], row["reduction"], row["penalty"], row["passed"])
    for row in data["contrasts"]:
        if row["reduction"] is not None and row["reduction"] < 0:
            print("Increase", row["method"], row["seed"], row["target"], row["metric"],
                  row["before"], row["after"], f'{-100*row["reduction"]:.3f}%')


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
