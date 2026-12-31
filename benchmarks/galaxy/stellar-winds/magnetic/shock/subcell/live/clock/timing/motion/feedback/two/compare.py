"""Audit the live two-spacing result against native, tracked and projected gas."""
import argparse
import csv
from pathlib import Path
from statistics import mean

from spacing import METHODS, SEEDS, preflight, prior, receipts, require
import assess
import moving
import outcome
import partition
from handoff import pick
from snapshots import BANDS, H, V, check, content, digest, numbers, read, verify_jump

LIVE = tuple(k+"-split" for k in METHODS)
MODES = ("native", *METHODS, *LIVE)
EXTRA = ("FEED ", "SAFE ", "OUTER ", "DRIFT ")
METRICS = ("density", "pressure", "entropy")
GROUPS = ("central", "others")


def prefix(body, mode):
    before = prior.packet("profiles", mode, dict(prior.commands("profiles"))[mode])
    original, measured = (list(content(q)) for q in (before, body))
    end = next(i for i, line in enumerate(original) if line.startswith("SWITCH "))
    require(original[:end] == measured[:end], "changed first gas interval")
    require(original[end].replace("SWITCH ", "OUTER ") == measured[end], "first restart")
    require(assess.first_cells(original) == assess.first_cells(measured), "first states")


def decode(data, case, body, jump, baseline):
    seed, mode = case["seed"], case["method"]
    if seed == assess.SEED:
        prefix(body, mode)
    stripped = "\n".join(s for s in body.splitlines() if not s.startswith(EXTRA))
    run, stages, tracks = outcome.decode("quiet", seed, stripped, jump, baseline)
    records = iter(q for q in content(body) if q.startswith((*outcome.EXTRA, "SAFE ", "FEED ")))
    for i, step in enumerate(run.steps):
        feed = assess.tracked(records, i, mode, run.worst)
        index, *values = read(records, "SAFE", 6)
        require(int(index) == i, "step order")
        safe = assess.safety(values, run.worst)
        data["coverage"].append(dict(case, step=i, **feed, **safe))
    require(next(records, None) is None, "extra measurements")
    outer = iter(q for q in content(body) if q.startswith(("OUTER ", "DRIFT ")))
    previous = 0.
    for i in range(1, int(run.switch[1])+1):
        restart = digest(outer, "OUTER")
        t = float(restart[0])
        require(int(restart[1]) == i and t > previous and
                any(abs(step["t"]-t) <= 1e-12 for step in run.steps), "outer clock")
        previous = t
        a, b, e = numbers(read(outer, "DRIFT", 3))
        require(max(abs(a), abs(b), abs(e)) <= 1e-10, "conservation")
        data["outer"].append(dict(case, index=i, t=t, restart=restart[2], sites=restart[3],
                                  mass=a, momentum=b, energy=e))
    require(next(outer, None) is None and restart == run.switch, "final restart")
    require((a, b, e) == run.checks[:3], "final conservation")
    return run, stages, tracks


def scores(data, case, run, sample, changes=None):
    rows = {group: [] for group in GROUPS}
    for label, item in run.cells.items():
        group = "central" if item["band"] == .5 else "others"
        q = item["points"]["TWO"]
        if changes is None:
            errors = dict(density=q["density"], pressure=q["pressure"], entropy=q["L"])
        else:
            errors = moving.previous.projection(q, changes[label]["split"])
            require(errors is not None, "invalid previous projection")
        rows[group].append(errors)
        data["cells"].append(dict(case, label=label, group=group, x=q["x"], volume=q["v"], **errors))
    for group, n in zip(GROUPS, (128, 384)):
        require(len(rows[group]) == n, "label count")
        stats = moving.previous.stats(rows[group], METRICS)
        data["endpoints"].append(dict(case, group=group, t=sample["t"],
                                      travel=sample["travel"], **stats))


def record(data, case, run, stages, tracks):
    cut = next(i for i, s in enumerate(run.steps) if s["travel"] >= 2.)
    sample = run.steps[cut]
    scores(data, case, run, sample)
    data["cases"].append(dict(case, steps=len(run.steps), used=cut+1, t=sample["t"],
                              travel=sample["travel"], outer_steps=int(run.switch[1]),
                              outer_time=float(run.switch[0]), restart=run.switch[2], sites=run.switch[3],
                              final_mass=run.checks[0], final_momentum=run.checks[1],
                              final_energy=run.checks[2], min_rho=run.checks[3], min_p=run.checks[4],
                              retries=run.checks[5], **run.worst))
    for i, s in enumerate(run.steps):
        data["steps"].append(dict(case, step=i, used=i <= cut, t=s["t"], dt=s["dt"],
                                  travel=s["travel"], central=s["bands"][.5]["mae"],
                                  others=mean(s["bands"][k]["mae"] for k in BANDS[1:])))
    for band in BANDS:
        data["budgets"].extend(dict(case, band=band, **row) for row in outcome.errors(run, band))
    if tracks:
        data["tracks"].extend(dict(case, **row) for row in tracks)
        data["faces"].extend(dict(case, **row) for row in stages)
        data["windows"].extend(dict(case, **row) for row in outcome.windows(stages))


def compare(data, method, seed):
    mode = method+"-split"
    lookup = {(q["method"], q["group"]): q for q in pick(data["endpoints"], seed=seed)}
    for reference in ("native", method, method+"-projected"):
        case = dict(seed=seed, method=mode, baseline=reference)
        for group in GROUPS:
            a = lookup[reference, group]
            b = lookup[mode, group]
            for metric in METRICS:
                old, new = a[metric+"_mae"], b[metric+"_mae"]
                data["contrasts"].append(dict(case, group=group, metric=metric,
                                              before=old, after=new, change=new-old,
                                              reduction=1.-new/old if old else None))
        if not reference.endswith("-projected"):
            start = lookup[reference, "central"]["entropy_mae"]
            trial = lookup[mode, "central"]["entropy_mae"]
            gain = 1.-trial/start
            before = lookup[reference, "others"]["entropy_mae"]
            after = lookup[mode, "others"]["entropy_mae"]
            penalty = after-before
            data["screens"].append(dict(case, start=start, trial=trial, reduction=gain, before=before,
                                        after=after, penalty=penalty, passed=gain >= .20 and penalty <= .005))

    # The historical window estimator uses instantaneous reference fluxes.
    # A corrected endpoint row includes its share of a step integral.
    for q in pick(data["windows"], method=mode, seed=seed):
        key = dict(seed=seed, window=q["window"], zone=q["zone"])
        previous, = pick(data["windows"], method=method, **key)
        for k in ("mass", "absolute", "momentum", "energy"):
            a, b = abs(previous[k]), abs(q[k])
            data["window_changes"].append(dict(key, method=mode, baseline=method, metric=k,
                                               before=a, after=b, change=b-a))


def verify():
    preflight()
    packets = receipts()
    data = {k: [] for k in ("cases", "steps", "outer", "coverage", "cells", "endpoints", "budgets",
                            "tracks", "faces", "windows", "window_changes", "screens", "contrasts", "geometry")}
    for seed in SEEDS:
        raw = partition.original("native", seed)
        jump = numbers(read(content(raw), "START", 7)[4:])
        verify_jump(jump, 0.)
        native = outcome.original("quiet", seed, jump)
        record(data, dict(seed=seed, method="native"), native, [], [])
        for method in METHODS:
            tag = f"{method}-{seed}"
            tracked, stages, tracks = outcome.decode("quiet", seed, partition.original(method, seed),
                                                      jump, native)
            record(data, dict(seed=seed, method=method), tracked, stages, tracks)
            body = prior.prior.packet("profiles", tag, dict(prior.prior.commands("profiles"))[tag])
            archive, _, changes, _, _ = moving.parse(method, seed, body, jump)
            require(archive.switch == tracked.switch and archive.cells == tracked.cells,
                    "different projection history")
            sample = next(s for s in archive.steps if s["travel"] >= 2.)
            scores(data, dict(seed=seed, method=method+"-projected"), archive, sample, changes)
            case = dict(seed=seed, method=method+"-split")
            live, stages, tracks = decode(data, case, packets[tag], jump, native)
            require(live.switch[2] != tracked.switch[2], "inactive correction")
            record(data, case, live, stages, tracks)
            for label, item in live.cells.items():
                points = item["points"]
                a = tracked.cells[label]["points"]
                b = native.cells[label]["points"]
                require(points["ZERO"] == a["ZERO"] == b["ZERO"], "unequal start")
                for k in ("t", "v", "x", "exact", "left", "down", "right"):
                    require(points["FIRST"][k] == a["FIRST"][k] == b["FIRST"][k], "first geometry")
                data["geometry"].append(dict(case, label=label,
                                             dt=points["TWO"]["t"]-a["TWO"]["t"],
                                             dx=(points["TWO"]["x"]-a["TWO"]["x"])/H,
                                             dv=(points["TWO"]["v"]-a["TWO"]["v"])/V))
            compare(data, method, seed)
    return data


def report(data):
    cases = [q for q in data["cases"] if q["method"] in LIVE]
    print("New gas steps", sum(q["steps"] for q in cases), "through sample", sum(q["used"] for q in cases))
    for k in ("available", "paired", "active", "roots", "absent"):
        print(k, sum(q[k] for q in data["coverage"]))
    for key in ("min_rho", "min_p"):
        print("min", key, min(q[key] for q in cases+data["coverage"]))
    for key in ("mass", "momentum", "energy", "volume", "sweep", "ledger", "motion", "conserved",
                "live mass ledger", "live face ledger", "clock", "retries"):
        print("max", key, max(abs(q[key]) for q in cases+data["outer"] if key in q))
    for method in (*MODES, "area-projected", "margin-projected"):
        for group in GROUPS:
            rows = pick(data["endpoints"], method=method, group=group)
            print(method, group, *(f"{mean(q[k] for q in rows):+.9f}"
                                   for k in ("density", "pressure", "entropy",
                                             "density_mae", "pressure_mae", "entropy_mae")))
    for q in data["screens"]:
        print("Screen", q["method"], q["seed"], q["baseline"], q["reduction"], q["penalty"], q["passed"])
    for q in data["contrasts"]:
        if q["change"] > 0.:
            print("Increase", q["method"], q["seed"], q["baseline"], q["group"], q["metric"], q["change"])
    for metric in ("mass", "absolute", "momentum", "energy"):
        rows = pick(data["window_changes"], metric=metric)
        print("Window increases", metric, sum(q["change"] > 0. for q in rows), "of", len(rows))
    for mode in LIVE:
        for window, _, _ in outcome.WINDOWS:
            rows = pick(data["window_changes"], metric="absolute", method=mode, window=window, zone="all")
            print("Absolute mass", mode, window, *(mean(q[k] for q in rows) for k in ("before", "after")))
    for q in cases:
        print("Clock", q["method"], q["seed"], q["used"], q["steps"], q["t"], q["travel"])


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
