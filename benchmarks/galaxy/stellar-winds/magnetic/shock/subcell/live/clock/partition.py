"""Reproduce the quiet-mesh clock ladder and split the integration remainder."""
import argparse
import csv
from math import fsum
from pathlib import Path
from statistics import mean

from ladder import FACTORS, METHODS, SEEDS, prior, receipts, require
import outcome
import plan
from handoff import pick
from mass import check, content, digest, numbers, read, verify_jump
from snapshots import COLUMNS, V, profile

EXTRA = ("LEVEL ", "CUTS ", "QUAD ")
PARTS = ("frozen", "interaction", "moving")
KEYS = ("density", "pressure")
ERRORS = ("mae", "density_mae", "pressure_mae")


def controls(rows):
    jump = numbers(read(content(rows["jump"]), "JUMP", 3))
    verify_jump(jump, 0.)
    for key in ("observer", "base", "half", "quarter"):
        lines = rows[key].splitlines()
        plain, traced = (digest(iter([next(l for l in lines if l.startswith(tag+" "))]), tag)
                         for tag in ("PLAIN", "TRACED"))
        require(plain == traced, "changed observer restart " + key)
        if key != "observer":
            checked = [q for q in lines if q.startswith("CUTS ")]
            require(checked and len(checked) == sum(q.startswith("STEP ") for q in lines), key)
    for method in prior.METHODS:
        require("TRACK 0 0 " in rows[method] and "ACTIVE " in rows[method], "live preflight")
    return jump


def original(method, seed):
    if method == "native":
        source, tag = plan, f"original-quiet-{seed}"
    else:
        source, tag = prior, f"{method}-quiet-{seed}"
    return source.packet("profiles", tag, dict(source.commands("profiles"))[tag])


def standard(body):
    records = list(content(body))
    return records[:records.index("ok")+1]


def decode(body, method, seed, factor, jump, reference):
    raw = "\n".join(line for line in body.splitlines() if not line.startswith(EXTRA))
    if factor == 1:
        require(standard(raw) == standard(original(method, seed)), f"history changed {method} {seed}")
    if method == "native":
        run = profile("original", "quiet", seed, raw, jump)
    else:
        run, _, _ = outcome.decode("quiet", seed, raw, jump, reference)
    require(run.initial == reference.initial and run.geometry == reference.geometry, "different input")
    extra = iter(line for line in content(body) if line.startswith(EXTRA))
    level, cfl, steps = read(extra, "LEVEL", 3)
    require((int(level), float(cfl), int(steps)) == (factor, .3/factor, 4*factor), "clock setting")
    cells = {key: v["points"]["TWO"] for key, v in run.cells.items() if v["band"] == .5}
    require(len(cells) == 128, "central group")
    cut = next(k for k, q in enumerate(run.steps) if q["travel"] >= 2.)
    contributions = []
    for step in range(len(run.steps)):
        if step == cut:
            for _ in range(128):
                ident, *raw_terms = read(extra, "QUAD", 22)
                ident = int(ident)
                q = cells.pop(ident)
                terms = [v / V for v in numbers(raw_terms)]
                parts = [terms[j:j+7] for j in range(0, 21, 7)]
                for k, key in enumerate(COLUMNS):
                    check(run.worst, "split " + key,
                          fsum(part[k] for part in parts) - q["terms"]["integration"][k])
                for name, part in zip(PARTS, parts):
                    check(run.worst, "part energy", part[4] - part[5] - part[6])
                    contributions.append(dict(label=ident, term=name, **dict(zip(COLUMNS, part)),
                                              density=V * part[0] / q["exact"][0],
                                              pressure=V * part[6] / q["exact"][6]))
        i, geometry, residual = read(extra, "CUTS", 3)
        require(int(i) == step, "cut order")
        geom, defect = numbers((geometry, residual))
        check(run.worst, "cross geometry", geom)
        check(run.worst, "step split", defect)
    require(not cells and next(extra, None) is None, "remaining labels or records")
    return run, contributions


def append(data, method, factor, seed, run, reference, contributions):
    case = dict(factor=factor, method=method, seed=seed)
    live = {k: [] for k in ("trajectory", "endpoints", "cases", "screens", "errors")}
    outcome.append(live, method, "quiet", seed, run, reference)
    first = next(i for i, step in enumerate(run.steps) if step["travel"] >= 2.)
    steps = run.steps[:first+1]
    live["cases"][0].update(courant=.3/factor, outer_steps=int(run.switch[1]),
                            outer_time=float(run.switch[0]), sample_steps=len(steps),
                            sample_time=steps[-1]["t"], travel=steps[-1]["travel"],
                            mean_dt=mean(q["dt"] for q in steps), max_dt=max(q["dt"] for q in steps))
    for step, summary in zip(run.steps, live["trajectory"]):
        summary.update(t=step["t"], dt=step["dt"])
    for key, rows in live.items():
        data[key].extend(dict(factor=factor, **row) for row in rows)
    data["cells"].extend(dict(case, **r) for r in contributions)
    for name in PARTS:
        subset = pick(contributions, term=name)
        values = {k: mean(r[k] for r in subset) for k in KEYS}
        values.update({k+"_mae": mean(abs(r[k]) for r in subset) for k in KEYS})
        data["errors"].append(dict(case, mode="quiet", band=.5, term=name, **values))
    for key in KEYS:
        total = pick(live["errors"], band=.5, term="integration")[0][key]
        check({}, "summed "+key, total - fsum(r[key] for r in contributions)/128.)


def verify():
    previous = outcome.verify()
    require(len(previous["screens"]) == 12 and all(q["passed"] for q in previous["screens"]),
            "live prerequisite")
    rows = receipts()
    jump = controls(rows["controls"])
    data = {k: [] for k in ("trajectory", "endpoints", "cases", "screens", "errors", "cells", "changes")}
    for seed in SEEDS:
        base = outcome.original("quiet", seed, jump)
        for factor in FACTORS:
            reference = base
            for method in METHODS:
                body = rows["profiles"][f"r{factor}-{method}-{seed}"]
                run, terms = decode(body, method, seed, factor, jump, reference)
                if method == "native":
                    reference = run
                append(data, method, factor, seed, run, reference, terms)
        for method in METHODS:
            rows_at_seed = pick(data["endpoints"], method=method, seed=seed, band=.5)
            require([r["factor"] for r in rows_at_seed] == list(FACTORS), "level order")
            for a, b in zip(rows_at_seed, rows_at_seed[1:]):
                data["changes"].append(dict(method=method, seed=seed, start=a["factor"], stop=b["factor"],
                                            **{k: b[k] - a[k] for k in ERRORS}))
    return data


def report(data):
    cases = data["cases"]
    print("Gas steps", sum(r["steps"] for r in cases))
    for key in dict.fromkeys(k for row in cases for k in row):
        if key not in ("factor", "method", "mode", "seed"):
            fn = min if key.startswith("min_") else max
            print(fn.__name__, key, fn(r[key] for r in cases if key in r))
    for method in METHODS:
        for factor in FACTORS:
            case = dict(method=method, factor=factor)
            sample = pick(cases, **case)
            result = pick(data["endpoints"], band=.5, **case)
            print(method, factor, "steps", *(r["sample_steps"] for r in sample),
                  "mean dt", f'{mean(q["mean_dt"] for q in sample):.7f}', "mean travel",
                  f'{mean(q["travel"] for q in sample):.7f}')
            print("  errors", *(f"{mean(q[k] for q in result):+.7f}" for k in (*ERRORS, *KEYS)))
            for term in ("frozen", "interaction", "moving", "integration", "faces", "initial", "slip"):
                group = pick(data["errors"], band=.5, term=term, **case)
                print(" ", term, *(f"{mean(q[k] for q in group):+.7f}"
                                    for k in (*KEYS, "density_mae", "pressure_mae")))
            for r in pick(data["screens"], **case):
                print(" ", r["seed"], f'{100*r["reduction"]:+.3f}%', f'{r["penalty"]:+.7f}', r["passed"])
    for row in data["changes"]:
        for key in ERRORS:
            if row[key] > 0.:
                print("Increase", row["method"], row["seed"], row["stop"], key, row[key])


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
