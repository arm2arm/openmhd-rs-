"""Audit one matched gas interval and compare the first and last gas states."""
import argparse
import csv
from math import fsum
from pathlib import Path
from statistics import mean

from interval import BASE, METHODS, SPLIT, prior, receipts, require
import moving
import partition
from snapshots import (BANDS, V, check, content, digest, numbers, point, read,
                       step, terms, verify_jump)

SEED = 104729
EVENTS = ("FIRST", "LAST")
STEPS = ("TRACK ", "LIVE ", "CLOSE ", "STEP ")
RESULTS = ("density", "pressure", "L")


def first_cells(lines):
    return [lines[i:i+9] for i, line in enumerate(lines) if line.startswith("LABEL ")]


def archive(mode, text):
    measured = list(content(text))
    case = mode.removesuffix("-split")
    before = list(content(partition.original(case, SEED)))
    require(measured[:3] == before[:3], "changed setup or input digest")
    if mode in BASE:
        prefix = [q for q in measured if q.startswith(STEPS)]
        expected = [q for q in before if q.startswith(STEPS)]
        require(prefix == expected[:len(prefix)], "changed gas trajectory " + case)
        require(first_cells(measured) == first_cells(before), "changed first endpoint")
        if case in METHODS:
            tag = f"{case}-{SEED}"
            known = prior.packet("profiles", tag, dict(prior.commands("profiles"))[tag])
            record = next(q for q in content(known) if q.startswith("MOTION 0 "))
            require([q for q in measured if q.startswith("MOTION ")] == [record],
                    "changed first moving-face estimate")
    return iter(measured)


def tracked(lines, index, mode, worst):
    for j in (0, 1):
        i, side, total, used, residual, delta = read(lines, "TRACK", 6)
        require((int(i), int(side)) == (index, j) and 0 < int(used) < int(total), "track order")
        if j == 0:
            opening = int(used)
        error, amount = numbers((residual, delta))
        check(worst, "tracked", error)
        require(amount >= 0., "invalid flux change")
    feed = {}
    if mode in SPLIT:
        values = read(lines, "FEED", 8)
        i, available, paired, active, roots, absent = map(int, values[:6])
        largest, residual = numbers(values[6:])
        require(i == index and opening == available >= paired >= active >= 0 and
                min(roots, absent, largest) >= 0, "selection counts")
        check(worst, "motion", residual)
        feed = dict(available=available, paired=paired, active=active, roots=roots,
                    absent=absent, largest=largest, residual=residual)
    shared = []
    for j in (0, 1):
        for k in range(3):
            i, side, zone, count, *rest = read(lines, "LIVE", 9)
            require((int(i), int(side), int(zone)) == (index, j, k) and int(count) >= 0,
                    "boundary order")
            exact, difference, absolute, momentum, energy = numbers(rest)
            require(absolute+1e-14 >= abs(difference) and min(momentum, energy) >= 0.,
                    "bad absolute boundary sum")
            shared.append(exact+difference)
    i, *values = read(lines, "CLOSE", 4)
    require(int(i) == index, "mass ledger order")
    change, transfer, slip = numbers(values)
    check(worst, "mass closure", change-transfer-slip)
    check(worst, "face closure", transfer-fsum(shared))
    return feed


def safety(values, worst):
    rho, p, mass, momentum, energy = numbers(values)
    require(min(rho, p) > 0., "lost positivity")
    for field, drift in zip(("mass", "momentum", "energy"), (mass, momentum, energy)):
        check(worst, field, drift)
    return dict(min_rho=rho, min_p=p, mass=mass, momentum=momentum, energy=energy)


def states(lines, jump, steps, worst):
    cells = {}
    for slot in range(512):
        ident = int(read(lines, "LABEL", 1)[0])
        col = 44+slot//64
        require(ident == 512*(col//8)+(slot%64)*8+col%8, "wrong cell label")
        start = point(lines, "ZERO", jump, worst)
        require(start["t"] == 0., "starting clock")
        item = dict(band=abs(col+.5-48), ZERO=start)
        for event, when in zip(EVENTS, (steps[0], steps[-1])):
            q = point(lines, event, jump, worst)
            check(worst, "event", q["t"]-when["t"])
            terms(lines, start, q, worst)
            item[event] = q
        cells[ident] = item
    require(next(lines) == "ok", "incomplete gas interval")
    for event, when in zip(EVENTS, (steps[0], steps[-1])):
        for band in BANDS:
            group = [q[event] for q in cells.values() if q["band"] == band]
            require(len(group) == 128, "cell group")
            for key, known in when["bands"][band].items():
                check(worst, "moments", mean(p[key] for p in group)-known)
    return cells


def parse(mode, text, data):
    lines = archive(mode, text)
    case, mesh, n, seed, *values = read(lines, "START", 7)
    require((case, mesh, int(n), int(seed)) == ("original", "quiet", 96, SEED), mode)
    jump = numbers(values)
    verify_jump(jump, 0.)
    read(lines, "INITIAL", 8)
    initial = digest(lines, "INPUT")
    steps, estimates, worst = [], {}, {}
    sequence = lines
    for index in range(sum(row.startswith("STEP ") for row in text.splitlines())):
        feed = {} if mode == "native" else tracked(sequence, index, mode, worst)
        i, *scores = read(sequence, "SAFE", 6)
        require(int(i) == index, "safety order")
        safe = safety(scores, worst)
        if index == 0 and mode in METHODS:
            read(sequence, "MOTION", 18)
            for _ in range(512):
                label, *values = read(sequence, "ESTIMATE", 6)
                estimates[int(label)] = numbers(values)
        record = step(next(sequence), steps, jump, worst)
        steps.append(record)
        bands = record["bands"]
        data["steps"].append(dict(mode=mode, step=index, t=record["t"], dt=record["dt"],
                                  travel=record["travel"], central_entropy=bands[.5]["mae"],
                                  other_entropy=mean(bands[k]["mae"] for k in BANDS[1:]),
                                  **safe, **feed))
    switch = digest(sequence, "SWITCH")
    check(worst, "outer clock", float(switch[0])-steps[-1]["t"])
    require(int(switch[1]) == 1 and len(steps) >= 2, "wrong interval length")
    model, mass, momentum, energy, rho, p, added, retries = read(sequence, "END", 8)
    require(model == mode and float(added) == 0. and int(retries) == 0, "floor or retry")
    final = safety((rho, p, mass, momentum, energy), worst)
    require(tuple(map(int, read(sequence, "HISTORY", 2))) == (len(steps), 512), "history")
    cells = states(sequence, jump, steps, worst)
    if mode in METHODS:
        require(estimates.keys() == cells.keys() and any(any(q) for q in estimates.values()),
                "missing or inactive estimates")
    if mode in SPLIT:
        first = next(q for q in data["steps"] if q["mode"] == mode)
        require(first["roots"] > 0 and first["largest"] > 0., "inactive first step")
    data["outer"].append(dict(mode=mode, time=float(switch[0]), steps=len(steps),
                              restart=switch[2], sites=switch[3], **final))
    return dict(mode=mode, initial=initial, switch=switch, cells=cells, steps=steps,
                estimates=estimates, worst=worst)


def verify_pair(run, native, base, data):
    mode = run["mode"]
    require(run["initial"] == native["initial"] and run["switch"][0] == native["switch"][0],
            "different input or outer time")
    require(run["steps"][0]["t"] == native["steps"][0]["t"], "first time")
    for label, item in run["cells"].items():
        original = native["cells"][label]
        require(item["ZERO"] == original["ZERO"], "unequal gas setup")
        first = item["FIRST"]
        require(all(first[k] == original["FIRST"][k] for k in ("v", "x", "exact", "left", "down", "right")),
                "different first move")
        if mode in SPLIT:
            previous = base["cells"][label]["FIRST"]["actual"]
            prediction = base["estimates"][label]
            for i, field in enumerate(("mass", "px", "py", "pz", "energy")):
                actual = first["actual"][i]-previous[i]
                mismatch = (actual-prediction[i])/V
                check(run["worst"], "first "+field, mismatch)
                data["changes"].append(dict(mode=mode, label=label, field=field,
                                            expected=prediction[i]/V, actual=actual/V, error=mismatch))
    if mode in SPLIT:
        require(run["switch"][2] != base["switch"][2], "unchanged restart")
    data["cases"].append(dict(mode=mode, **run["worst"]))


def endpoints(run, data):
    mode = run["mode"]
    for event, when in zip(EVENTS, (run["steps"][0], run["steps"][-1])):
        for group in ("central", "others"):
            sample = []
            for label, item in run["cells"].items():
                if (group == "central") != (item["band"] == .5):
                    continue
                q = item[event]
                sample.append(q)
                data["cells"].append(dict(mode=mode, event=event, group=group, label=label,
                                          **{k: q[k] for k in ("x", "v", "rho", "p", "rho_ref", "p_ref", *RESULTS)}))
            stats = {}
            for field in RESULTS:
                values = [q[field] for q in sample]
                stats[field] = mean(values)
                stats[field+"_mae"] = mean(map(abs, values))
            data["endpoints"].append(dict(mode=mode, event=event, group=group, time=when["t"], **stats))


def comparisons(data):
    lookup = {(q["mode"], q["event"], q["group"]): q for q in data["endpoints"]}
    for mode in SPLIT:
        for reference in ("native", mode.removesuffix("-split")):
            for event in EVENTS:
                for group in ("central", "others"):
                    old = lookup[reference, event, group]
                    new = lookup[mode, event, group]
                    for field in RESULTS:
                        a, b = old[field+"_mae"], new[field+"_mae"]
                        reduction = 1.-b/a if a > 0 else None
                        data["contrasts"].append(dict(mode=mode, baseline=reference, event=event,
                                                      group=group, field=field, before=a, after=b,
                                                      change=b-a, reduction=reduction))
                before = lookup[reference, event, "central"]["L_mae"]
                gain = 1.-lookup[mode, event, "central"]["L_mae"]/before
                penalty = lookup[mode, event, "others"]["L_mae"]-lookup[reference, event, "others"]["L_mae"]
                data["screens"].append(dict(mode=mode, baseline=reference, event=event,
                                            reduction=gain, penalty=penalty,
                                            passed=gain >= .20 and penalty <= .005))


def verify(controls_only=False):
    old = moving.verify()
    require(len(old["screens"]) == 12 and all(q["passed"] for q in old["screens"]),
            "previous moving replay")
    packets = receipts(controls_only)
    data = {k: [] for k in ("steps", "outer", "cases", "cells", "endpoints", "changes",
                            "contrasts", "screens")}
    runs = {mode: parse(mode, packets["controls"][mode], data) for mode in BASE}
    if not controls_only:
        for mode in SPLIT:
            runs[mode] = parse(mode, packets["profiles"][mode], data)
    for mode, run in runs.items():
        verify_pair(run, runs["native"], runs[mode.removesuffix("-split")], data)
        endpoints(run, data)
    if not controls_only:
        comparisons(data)
    return data


def report(data):
    for row in data["outer"]:
        print(row["mode"], row["steps"], row["time"], row["min_rho"], row["min_p"])
    for row in data["endpoints"]:
        print(row["mode"], row["event"], row["group"],
              *(f"{row[k]:+.10f}" for k in ("density", "pressure", "L", "density_mae", "pressure_mae", "L_mae")))
    for q in data["screens"]:
        print("Screen", q["mode"], q["baseline"], q["event"], q["reduction"], q["penalty"], q["passed"])
    for q in data["contrasts"]:
        if q["change"] > 0:
            print("Increase", q["mode"], q["baseline"], q["event"], q["group"], q["field"], q["change"])
    for key in ("min_rho", "min_p"):
        print("min", key, min(q[key] for q in data["steps"]+data["outer"]))
    for key in ("mass", "momentum", "energy", "conserved", "volume", "sweep", "ledger", "motion"):
        print("max", key, max(q.get(key, 0.) for q in data["cases"]))
    if data["changes"]:
        print("max first discrepancy", max(abs(q["error"]) for q in data["changes"]))
        for mode in SPLIT:
            sample = [q for q in data["steps"] if q["mode"] == mode]
            print("FEED", mode, *(sum(q[k] for q in sample)
                                  for k in ("available", "paired", "active", "roots", "absent")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controls", action="store_true")
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    data = verify(args.controls)
    report(data)
    if args.csv:
        args.csv.mkdir(exist_ok=True, parents=True)
        for key, rows in data.items():
            if rows:
                with (args.csv / (key + ".csv")).open("w", newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=dict.fromkeys(k for r in rows for k in r))
                    writer.writeheader()
                    writer.writerows(rows)
