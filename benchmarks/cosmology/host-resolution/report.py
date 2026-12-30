"""Reduce compact archived statistics. No force or source integration."""

import gzip
import json
import math
from pathlib import Path
import statistics
import sys

from sampling import BOX, CUTS, KEEP, cuts, require, select, tilings


def median(values):
    values = [x for x in values if x is not None]
    return statistics.median(values) if values else None


def summarize(snapshot, limit):
    rows = select(snapshot, limit)
    all_rows = select(snapshot, KEEP)
    samples = [r["sample"] for r in rows]
    n = len(rows)
    total = sum(r["n"] for r in all_rows)
    softening = .04 * BOX / snapshot["side"]
    return dict(limit=limit, count=n, abundance=n/BOX**3,
                retained_mass_share=sum(r["n"] for r in rows)/total if total else None,
                empty=sum(s["cells"] == 0 for s in samples),
                has_dense=sum(s["above"] > 0 for s in samples),
                median_cells=median(s["cells"] for s in samples),
                median_effective=median(s["effective"] for s in samples),
                median_radius_in_cells=median(s["across"] for s in samples),
                median_radius_in_softenings=median(r["r90"]/softening for r in rows))


def population(data):
    rows = data["snapshots"]
    lo, hi = rows[0], rows[-1]
    require(len(rows) == 13 and lo["side"] == 32 and
            all(r["side"] == 64 and r["dm"] == hi["dm"] for r in rows[1:]), "series")
    require(all(r["code"] == data["code"] and r["a"] > 0 for r in rows) and
            all(r["a"] < s["a"] for r, s in zip(rows[1:], rows[2:])), "clock")
    require(lo["a"] == hi["a"] and abs(hi["a"]-1) <= 1e-6, "endpoint")
    out = {}
    for c in CUTS:
        bounds = cuts(lo, hi, c)
        n_lo, n_hi = bounds["nominal"]
        native = [summarize(r, c) for r in (lo, hi)]
        common = [native[0], summarize(hi, n_hi)]
        strict = [len(select(r, i)) for r, i in zip((lo, hi), bounds["strict"])]
        out[str(c)] = dict(cuts=bounds, native=native, nominal=common, strict_counts=strict,
                           finer_only_interval=len(select(hi, n_lo, n_hi)))
    history = []
    for r in rows:
        counts = {str(c): len(select(r, c)) for c in (64, 100, 512, 800)}
        history.append(dict(side=r["side"], a=r["a"], counts=counts, above=r["above"],
                            max_over_threshold=r["max_density"]/data["threshold"]))
    return dict(code=data["code"], comparisons=out, history=history, threshold=data["threshold"])


def context(data):
    epochs = []
    for e in data["epochs"]:
        counts = {}
        for edge in (128, 256):
            values = [v[data["edges"].index(edge)] for v in e["counts"].values()]
            counts[str(edge)] = [min(values), max(values)]
        epochs.append(dict(a=e["a"], ranges=counts))
    groups = {}
    for clock, rows in data["catalogues"].items():
        edges = data["edges"] + [64**3+1]
        histogram = [sum(lo <= r[0] < hi for r in rows) for lo, hi in zip(edges, edges[1:])]
        require(sum(histogram) == len(rows) and
                histogram == data["epochs"][-1]["counts"]["eps020-"+clock], "C1 counts")
        groups[clock] = {str(c): tilings([r[1:] for r in rows if c <= r[0] < 2*c])
                         for c in (128, 256)}
    return dict(epochs=epochs, groups=groups, mass_msun_h=data["mass"]*1e10)


def flow():
    result = {}
    for side in (32, 64, 128):
        record = json.loads(Path(f"box{side}.json").read_bytes())
        initial = Path(f"box{side}-history.tsv").read_text().splitlines()[0].split()
        require(float(initial[0]) == 1/64 and record["a"] == 1 and record["side"] == side,
                "flow archive")
        gas = float(initial[8])*1e10/side**3
        dm = gas*(.308-.0482)/.0482
        spacing = BOX/side
        radius = record["halo"]["r200_comoving"]
        profile = record["halo"]["profile"]["gas"]
        require(len(profile) == 10 and min(profile) >= 0, "shells")
        result[str(side)] = dict(gas=gas, dm=dm, spacing=spacing, pm=.5*spacing,
                                epsilon=.04*spacing, radius=radius,
                                radius_over_epsilon=radius/(.04*spacing),
                                nonempty_shells=sum(x > 0 for x in profile),
                                native64=64*dm, native100=100*dm,
                                common64=64*(side//32)**3, common100=100*(side//32)**3)
    return result


if __name__ == "__main__":
    task = sys.argv[1]
    if task == "flow":
        report = flow()
    else:
        archive = json.loads(gzip.decompress(Path(task+".json.gz").read_bytes()))
        report = context(archive) if task == "c1" else population(archive)
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
