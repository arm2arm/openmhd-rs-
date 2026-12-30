"""Audit signed and absolute integrated gas transfer on matched histories."""
import argparse
import csv
from math import fsum, hypot
from pathlib import Path
from statistics import mean

from transfer import MODES, SEEDS, controls, preflight, prior, receipts, require
import outcome
import partition
from handoff import pick
from snapshots import content, numbers, read

WINDOWS = (*outcome.WINDOWS, ("full", 0., 2.))
EXTRA = ("CELLINT ", "FACEINT ")
SIDES = ("boundary", "internal")
ZONES = ("upstream", "mixed", "downstream")
TOPOLOGY = ("transient", "opening_only", "closing_only", "both")
CHECKS = ("positions", "opposite", "reference_reverse", "cell_ledger", "group_ledger")
DRIFT = ("rho", "pressure", "mass", "momentum", "energy")
SIGNED = ("mass", "px", "py", "pz", "total_energy")
ABS = ("absolute", "momentum", "energy")
FIELDS = (*SIGNED, *ABS)
FACE = ("accepted", "coarse", "gap", "pre_donor", "rows", "time", "donor", "instant")
CELL = ("exact", "fine_ref", "coarse_ref", "accepted", "rows", "time", "donor",
        "boundary", "internal")


def original(mode, seed):
    if not mode.endswith("-split"):
        return partition.original(mode, seed)
    tag = f"{mode.split('-')[0]}-{seed}"
    return prior.packet("profiles", tag, dict(prior.commands("profiles"))[tag])


def check(actual, expected, message):
    require(abs(actual-expected) <= 1e-10, message)


def unpack(values, terms):
    require(len(values) == len(terms)*len(FIELDS), "ledger shape")
    records = {}
    for i, term in enumerate(terms):
        a = i*len(FIELDS)
        row = dict(zip(FIELDS, numbers(values[a:a+len(FIELDS)])))
        signed = (abs(row["mass"]), hypot(row["px"], row["py"], row["pz"]),
                  abs(row["total_energy"]))
        for key, v in zip(ABS, signed):
            require(row[key] >= 0. and v <= row[key]+1e-12, "invalid absolute ledger")
        records[term] = row
    for k in SIGNED:
        check(records["accepted"][k], fsum(records[s][k] for s in ("rows", "time", "donor")),
              "row, temporal and donor balance")
        if terms == FACE:
            check(records["pre_donor"][k], records["accepted"][k]-records["donor"][k],
                  "pre-donor transfer")
            check(records["coarse"][k], records["accepted"][k]-records["gap"][k], "two rules")
            check(records["instant"][k], records["rows"][k], "endpoint rows")
        else:
            check(records["exact"][k], records["accepted"][k]+records["fine_ref"][k],
                  "actual change versus exact contents")
            check(records["accepted"][k], records["boundary"][k]+records["internal"][k],
                  "shared transfer")
            check(records["internal"][k], 0., "internal cancellation")
    return records


def observe(lines, data, step):
    i = step["step"]
    index, *parts = read(lines, "CELLINT", 1+len(CHECKS)+len(CELL)*len(FIELDS))
    checks = dict(zip(CHECKS, numbers(parts[:len(CHECKS)])))
    require(int(index) == i and all(0. <= q <= 1e-10 for q in checks.values()), "cell checks")
    cells = unpack(parts[len(CHECKS):], CELL)
    data["checks"].append(dict(step, **checks))
    for term, row in cells.items():
        data["steps"].append(dict(step, side="cells", zone="all", term=term, **row))
    for j, side in enumerate(SIDES):
        groups = []
        for z, zone in enumerate(ZONES):
            a, b, c, *parts = read(lines, "FACEINT", 7+len(FACE)*len(FIELDS))
            require((int(a), int(b), int(c)) == (i, j, z), "face order")
            counts = dict(zip(TOPOLOGY, map(int, parts[:4])))
            require(min(counts.values()) >= 0, "negative count")
            data["topology"].append(dict(step, side=side, zone=zone, **counts))
            rows = unpack(parts[4:], FACE)
            groups.append(rows)
            for term, row in rows.items():
                data["steps"].append(dict(step, side=side, zone=zone, term=term, **row))
        for term in FACE:
            combined = {k: fsum(q[term][k] for q in groups) for k in FIELDS}
            data["steps"].append(dict(step, side=side, zone="all", term=term, **combined))
            if side == "boundary" and term in ("accepted", "rows", "time", "donor"):
                for k in SIGNED:
                    check(cells[term][k], combined[k], "boundary flux into all central cells")


def history(data, previous, body, case):
    mode = case["method"]
    remove = EXTRA if mode.endswith("-split") else (*EXTRA, "SAFE ")
    old = original(mode, case["seed"])
    current = "\n".join(line for line in body.splitlines() if not line.startswith(remove))
    require(partition.standard(current) == partition.standard(old), f"history changed {case}")
    steps = pick(previous["steps"], **case)
    meta, = pick(previous["cases"], **case)
    require(len(steps) == meta["steps"] and meta["retries"] == 0., "gas step count or retry")
    lines = iter(s for s in content(body) if s.startswith((*EXTRA, "SAFE ")))
    start = 0.
    for i, s in enumerate(steps):
        step = dict(case, step=i, start=start, stop=s["travel"], dt=s["dt"])
        number, *vals = read(lines, "SAFE", 6)
        safe = dict(zip(DRIFT, numbers(vals)))
        require(int(number) == i == s["step"] and s["used"] == (start < 2.), "clock order")
        require(min(safe["rho"], safe["pressure"]) > 0. and
                all(abs(safe[k]) <= 1e-10 for k in DRIFT[2:]), "positivity or global gas drift")
        data["safety"].append(dict(step, used=s["used"], **safe))
        if s["used"]:
            observe(lines, data, step)
        start = s["travel"]
    require(next(lines, None) is None and start >= 2., "extra or incomplete measurement")
    record = {k: meta[k] for k in ("seed", "method", "steps", "used", "travel", "restart",
                                   "sites", "retries", "final_mass", "final_momentum",
                                   "final_energy", "sweep", "volume")}
    record.update(tracked_reverse=meta.get("patch and reverse"),
                  feedback_residual=meta.get("motion"))
    data["cases"].append(record)


def aggregate(data, previous):
    groups = {}
    for row in data["steps"]:
        key = tuple(row[k] for k in ("seed", "method", "side", "zone", "term"))
        groups.setdefault(key, []).append(row)
    for (seed, mode, side, zone, term), series in groups.items():
        key = dict(seed=seed, method=mode, side=side, zone=zone, term=term)
        for window, lo, hi in WINDOWS:
            rows = [r for r in series if lo <= r["start"] < hi]
            require(rows and rows[-1]["stop"] >= hi-1e-12, "incomplete window")
            sums = {k: fsum(q[k] for q in rows) for k in FIELDS}
            entry = dict(key, window=window, start=rows[0]["start"], stop=rows[-1]["stop"],
                         steps=len(rows), **sums)
            data["windows"].append(entry)
            if (mode != "native" and side == "boundary" and term == "instant"
                    and zone == "all" and window != "full"):
                old, = pick(previous["windows"], seed=seed, method=mode, window=window, zone=zone)
                for k in ("mass", *ABS):
                    check(entry[k], old[k], "instantaneous historical discrepancy "+k)
        if zone == "all" and term == ("exact" if side == "cells" else "accepted"):
            for k in ABS:
                total = fsum(r[k] for r in series)
                for rank, peak in enumerate(sorted(series, key=lambda x: -x[k])[:2], 1):
                    data["peaks"].append(dict(key, metric=k, rank=rank, step=peak["step"],
                                              start=peak["start"], stop=peak["stop"],
                                              value=peak[k], share=peak[k]/total))


def events(data):
    """Post hoc localization of the two largest mass increments."""
    lookup = {(q["seed"], q["method"], q["step"], q["side"], q["zone"], q["term"]): q
              for q in data["steps"]}
    for peak in pick(data["peaks"], side="cells", metric="absolute"):
        key = (peak["seed"], peak["method"], peak["step"])
        terms = {term: lookup[(*key, "cells", "all", term)]["absolute"] for term in CELL}
        for side in SIDES:
            for zone in ZONES:
                terms[side+"_"+zone] = lookup[(*key, side, zone, "accepted")]["absolute"]
        data["events"].append(dict(peak, **terms))


def compare(data):
    lookup = {(r["seed"], r["method"], r["window"], r["side"], r["zone"], r["term"]): r
              for r in data["windows"]}
    for (seed, mode, window, side, zone, term), q in lookup.items():
        if not mode.endswith("-split"):
            continue
        for baseline in ("native", mode.split("-")[0]):
            key = dict(seed=seed, method=mode, baseline=baseline, window=window,
                       side=side, zone=zone, term=term)
            a = lookup[seed, baseline, window, side, zone, term]
            for metric in ("mass", *ABS):
                before, after = abs(a[metric]), abs(q[metric])
                data["changes"].append(dict(key, metric=metric, before=before, after=after,
                                             change=after-before, increase=after > before))


def verify():
    previous = preflight()
    controls()
    packets = receipts("profiles")
    data = {k: [] for k in ("cases", "checks", "safety", "topology", "steps", "windows",
                            "peaks", "events", "changes")}
    for seed in SEEDS:
        for mode in MODES:
            history(data, previous, packets[f"{mode}-{seed}"], dict(seed=seed, method=mode))
    aggregate(data, previous)
    events(data)
    compare(data)
    return data


def report(data):
    print("Reproduced histories", len(data["cases"]), "all steps", len(data["safety"]),
          "through two spacings", len(data["checks"]))
    for label, keys in (("checks", CHECKS), ("safety", DRIFT[2:]),
                        ("cases", ("final_mass", "final_momentum", "final_energy",
                                   "retries", "sweep", "volume"))):
        for k in keys:
            print("max", k, max(abs(q[k]) for q in data[label]))
    for key in DRIFT[:2]:
        print("min", key, min(q[key] for q in data["safety"]))
    for side in SIDES:
        counts = pick(data["topology"], side=side)
        print(side, "transient, opening only, closing only, both",
              *(sum(q[k] for q in counts) for k in TOPOLOGY))

    for window in ("wide", "full"):
        for side in (*SIDES, "cells"):
            for term in (CELL if side == "cells" else FACE):
                for mode in MODES:
                    rows = pick(data["windows"], side=side, zone="all", term=term,
                                method=mode, window=window)
                    print(window, side, term, mode, *(f"{mean(q[k] for q in rows):+.9g}"
                                                     for k in ("mass", *ABS)))

    for method in MODES:
        for index in (0, 5):
            events_at_step = pick(data["events"], method=method, step=index)
            if events_at_step:
                print("Largest cell mass errors", method, "step", index,
                      "count", len(events_at_step), "mean exact, boundary, internal",
                      *(mean(q[k] for q in events_at_step) for k in ("exact", *SIDES)))
        for seed in SEEDS:
            case = pick(data["events"], method=method, seed=seed)
            print("Two largest", method, seed, [q["step"] for q in case],
                  "combined share", fsum(q["share"] for q in case))

    for window in ("wide", "full"):
        for rule in ("accepted", "coarse", "pre_donor"):
            sample = [q for q in data["changes"] if q["side"] in SIDES and q["zone"] == "all"
                      and q["term"] == rule and q["window"] == window and q["metric"] in ABS]
            print(window, rule, "smaller absolute face scores",
                  sum(q["change"] < 0. for q in sample), "/", len(sample))

    by_score = {}
    for q in data["changes"]:
        if q["zone"] == "all" and q["term"] == ("exact" if q["side"] == "cells" else "accepted"):
            label = (q["window"], q["side"], q["metric"])
            by_score.setdefault(label, []).append(q)
    for (window, side, metric), rows in by_score.items():
        worse = [q for q in rows if q["increase"]]
        print("Increases", window, side, metric, len(worse), "/", len(rows))
        for q in worse:
            print("  ", q["seed"], q["method"], q["baseline"], q["before"], q["after"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    tables = verify()
    report(tables)
    if args.csv:
        args.csv.mkdir(parents=True, exist_ok=True)
        for label, rows in tables.items():
            with (args.csv / (label+".csv")).open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
