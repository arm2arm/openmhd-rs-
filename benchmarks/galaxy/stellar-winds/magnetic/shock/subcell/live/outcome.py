"""Recompute the original two-spacing entropy test on each evolved trajectory."""
import argparse
import csv
from math import fsum
from pathlib import Path
from statistics import mean

from tracked import METHODS, MODES, SEEDS, receipts, require
import joint
import plan
from diagnose import groups
from handoff import CLASSES, WINDOWS, pick
from mass import ENDS, check, content, digest, numbers, read, verify_jump
from snapshots import BANDS, STAGES, V, profile

EXTRA = ("TRACK ", "LIVE ", "CLOSE ")
FIELDS = ("target", "mass", "absolute", "momentum", "energy")


def original(mode, seed, jump):
    tag = f"original-{mode}-{seed}"
    archived = plan.packet("profiles", tag, dict(plan.commands("profiles"))[tag])
    return profile("original", mode, seed, archived, jump)


def decode(mode, seed, text, jump, reference):
    raw = "\n".join(line for line in text.splitlines() if not line.startswith(EXTRA))
    run = profile("original", mode, seed, raw, jump)
    require(run.initial == reference.initial and run.geometry == reference.geometry,
            "changed original restart or geometry")
    require(run.switch != reference.switch, "alternative was inactive")
    lines = iter(line for line in content(text) if line.startswith(EXTRA))
    stages, tracks = [], []
    for i, step in enumerate(run.steps):
        for j, end in enumerate(ENDS):
            index, side, count, used, residual, difference = read(lines, "TRACK", 6)
            require((int(index), int(side)) == (i, j), "tracking order")
            total, active = int(count), int(used)
            require(0 < active < total, "empty or global replacement")
            error, delta = numbers((residual, difference))
            check(run.worst, "patch and reverse", error)
            require(delta >= 0., "invalid flux difference")
            tracks.append(dict(step=i, end=end, total=total, active=active, residual=error, delta=delta))
        stage = []
        for j, end in enumerate(ENDS):
            for k, zone in enumerate(CLASSES):
                index, side, which, count, *values = read(lines, "LIVE", 9)
                require((int(index), int(side), int(which)) == (i, j, k), "live class order")
                q = dict(zip(FIELDS, numbers(values)))
                require(int(count) >= 0 and (int(count) or not any(q.values())), "empty stratum")
                require(abs(q["mass"]) <= q["absolute"] + 1e-14 and
                        min(q["energy"], q["momentum"]) >= 0., "invalid absolute error")
                start = run.steps[i-1]["travel"] if i else 0.
                stage.append(dict(step=i, end=end, zone=zone, start=start, stop=step["travel"],
                                  faces=int(count), **q))
        index, *values = read(lines, "CLOSE", 4)
        require(int(index) == i, "mass ledger order")
        change, transfer, slip = numbers(values)
        check(run.worst, "live mass ledger", change - transfer - slip)
        check(run.worst, "live face ledger", transfer - fsum(r["mass"]+r["target"] for r in stage))
        stages.extend(stage)
    require(next(lines, None) is None and max(q["delta"] for q in tracks) > 0., "tracking records")
    return run, stages, tracks


def windows(stages):
    for window, lo, hi in WINDOWS:
        sample = [q for q in stages if lo <= q["start"] < hi]
        require(sample and sample[-1]["stop"] >= hi-1e-12, "incomplete window")
        for zone in (*CLASSES, "all"):
            rows = sample if zone == "all" else pick(sample, zone=zone)
            yield dict(window=window, zone=zone, start=sample[0]["start"], stop=sample[-1]["stop"],
                       faces=sum(r["faces"] for r in rows),
                       **{k: fsum(r[k] for r in rows) for k in FIELDS})


def endpoint(run):
    bands = next(r for r in run.steps if r["travel"] >= 2.)["bands"]
    return bands[.5]["mae"], mean(bands[k]["mae"] for k in BANDS[1:])


def errors(run, band):
    """Split fractional endpoint density and pressure errors by their exact denominators."""
    parts = {k: [] for k in ("initial", "faces", "slip", "integration", "between", "final")}
    for c in run.cells.values():
        if c["band"] != band:
            continue
        q = c["points"]["TWO"]
        terms = q["terms"]
        for name, i in (("density", 0), ("pressure", 6)):
            factor = V / q["exact"][i]
            values = dict(initial=c["points"]["ZERO"]["error"][i] * factor,
                          final=q["error"][i] * factor,
                          faces=(terms["old"][i] + terms["new"][i]) * factor)
            for tag in STAGES[2:]:
                values[tag] = terms[tag][i] * factor
            check({}, name, values["final"] - q[name])
            check({}, name, fsum(v for k, v in values.items() if k != "final") - q[name])
            for tag, x in values.items():
                parts[tag].append((name, x))
    for tag, rows in parts.items():
        fields = {}
        for name in ("density", "pressure"):
            data = [v for k, v in rows if k == name]
            fields[name] = mean(data)
            fields[name + "_mae"] = mean(map(abs, data))
        yield dict(term=tag, **fields)


def append(data, method, mode, seed, run, reference):
    case = dict(method=method, mode=mode, seed=seed)
    data["cases"].append(dict(case, steps=len(run.steps), mass=abs(run.checks[0]),
                              momentum=abs(run.checks[1]), energy=abs(run.checks[2]),
                              min_rho=run.checks[3], min_p=run.checks[4], retries=run.checks[5],
                              **run.worst))
    first = next(r for r in run.steps if r["travel"] >= 2.)
    for step, q in enumerate(run.steps):
        data["trajectory"].append(dict(case, step=step, travel=q["travel"], **q["bands"][.5]))
    for band in BANDS:
        data["endpoints"].append(dict(case, band=band, **groups(run, band, "TWO")))
        data["errors"].extend(dict(case, band=band, **v) for v in errors(run, band))
    if method != "native":
        previous, outer = endpoint(reference)
        current, adjacent = endpoint(run)
        reduction = 1 - current / previous
        penalty = adjacent - outer
        data["screens"].append(dict(case, travel=first["travel"], baseline=previous, trial=current,
                                    reduction=reduction, adjacent_before=outer,
                                    adjacent_after=adjacent, penalty=penalty,
                                    passed=reduction >= .20 and penalty <= .005))


def verify():
    fixed = joint.verify()
    require(tuple(joint.eligible(fixed)) == METHODS, "wrong eligible methods")
    packets = receipts()
    controls = packets["controls"]
    jump = numbers(read(content(controls["jump"]), "JUMP", 3))
    verify_jump(jump, 0.)
    observed = controls["observer"].splitlines()
    plain, traced = (digest(iter([next(l for l in observed if l.startswith(tag+" "))]), tag)
                     for tag in ("PLAIN", "TRACED"))
    require(plain == traced, "changed observer restart")
    for method in METHODS:
        require("TRACK 0 0 " in controls[method] and "ACTIVE " in controls[method], "smoke check")
    data = {k: [] for k in ("cases", "trajectory", "endpoints", "errors", "screens", "tracks", "stages", "windows")}
    for mode in MODES:
        for seed in SEEDS:
            baseline = original(mode, seed, jump)
            append(data, "native", mode, seed, baseline, baseline)
            for method in METHODS:
                case = dict(method=method, mode=mode, seed=seed)
                body = packets["profiles"][f"{method}-{mode}-{seed}"]
                run, stages, tracks = decode(mode, seed, body, jump, baseline)
                append(data, method, mode, seed, run, baseline)
                data["stages"].extend(dict(case, **r) for r in stages)
                data["tracks"].extend(dict(case, **r) for r in tracks)
                data["windows"].extend(dict(case, **r) for r in windows(stages))
    return data


def report(data):
    cases = [r for r in data["cases"] if r["method"] != "native"]
    print("New live gas steps", sum(r["steps"] for r in cases))
    print("Supported and total face evaluations", *(sum(r[k] for r in data["tracks"])
                                                     for k in ("active", "total")))
    for k in cases[0]:
        if k not in ("mode", "seed", "method"):
            f = min if k.startswith("min_") else max
            print(f.__name__, k, f(q[k] for q in cases))
    for mode in MODES:
        for method in ("native", *METHODS):
            group = pick(data["endpoints"], method=method, mode=mode, band=.5)
            print(mode, method, *(f"{k} {mean(r[k] for r in group):+.7f}" for k in
                                 ("travel", "mae", "density", "pressure", "density_mae", "pressure_mae")))
            for r in pick(data["screens"], method=method, mode=mode):
                print(" ", r["seed"], f'{100*r["reduction"]:+.3f}%', f'{r["penalty"]:+.7f}', r["passed"])
            for term in ("initial", "faces", "slip", "integration", "between", "final"):
                budget = pick(data["errors"], method=method, mode=mode, band=.5, term=term)
                print("  budget", term, *(f"{mean(r[k] for r in budget):+.7f}" for k in
                                          ("density", "pressure", "density_mae", "pressure_mae")))
            for zone in (*CLASSES, "all"):
                wide = pick(data["windows"], window="wide", zone=zone, mode=mode, method=method)
                if wide:
                    print("  wide", zone, *(f"{mean(r[k] for r in wide):+.7f}" for k in FIELDS))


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
