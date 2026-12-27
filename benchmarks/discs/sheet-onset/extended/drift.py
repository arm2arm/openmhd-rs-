#!/usr/bin/env python3
"""Recombine complete six-unit segments and account for finite-window stress differences."""
from hashlib import sha256
import json
import math
from pathlib import Path


HERE = Path(__file__).resolve().parent
GAS = {"g2": 2., "g53": 5/3}
FLUX = ("reynolds", "gravity", "viscous", "maxwell")
MEANS = FLUX + ("pressure", "q", "alpha", "cooling", "storage", "residual")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def check(a, b, label):
    require(math.isfinite(a) and math.isfinite(b) and math.isclose(a, b, abs_tol=1e-11, rel_tol=1e-11), label)


def average(rows, gamma):
    require(len(rows) in (3, 6) and gamma in GAS.values(), "sheet or duration")
    start = rows[0]["start"]
    require(all((r["start"], r["end"]) == (start+i, start+i+1) and r["cooling"] > 0
                and r["pressure"] > 0 and r["q"] > 0 and r["maxwell"] == 0
                and all(math.isfinite(r[k]) for k in MEANS) for i, r in enumerate(rows)), "unit windows")
    m = {k: math.fsum(r[k] for r in rows)/len(rows) for k in MEANS}
    stress = math.fsum(m[k] for k in FLUX)
    m.update(shear_power=1.5*stress, weighted=stress/(1.5*gamma*m["pressure"]),
             prediction=4/(9*gamma*(gamma-1)*20), cooling_law=m["pressure"]/((gamma-1)*20))
    check(m["storage"]+m["cooling"]-m["shear_power"], m["residual"], "energy identity")
    return m


def segment(rows, full, gamma):
    require(len(rows) == 6 and rows[0]["start"] in (0, 6, 12)
            and (full["start"], full["end"]) == (rows[0]["start"], rows[-1]["end"]), "segment epoch")
    means = average(rows, gamma)
    for k, value in means.items():
        check(value, full[k], "combined "+k)
    a, b = average(rows[:3], gamma), average(rows[3:], gamma)
    delta = {k: b[k]-a[k] for k in FLUX}
    for key in ("pressure", "q", "weighted"):
        delta[key] = (b[key]-a[key])/means["prediction" if key == "weighted" else key]
    law = means["cooling_law"]
    terms = dict(storage=means["storage"]/law, residual=-means["residual"]/law,
                 cooling=(means["cooling"]-law)/law)
    departure = means["weighted"]/means["prediction"]-1
    check(math.fsum(terms.values()), departure, "fractional stress identity")
    return dict(means=means, first=a, second=b, changes=delta, fractional_difference=departure,
                contributions=terms)


def reduce_cases(report):
    stop = report["through"]
    require(stop in (6, 12, 18), "unregistered duration")
    names = {f"{g}-{mode}-{cap}-{n}" for g in GAS for mode in ("axis", "lead", "phase")
             for cap in (256, 512) for n in range(6, stop+1, 6)}
    require(report["cases"].keys() == names, "incomplete extension")
    out = {}
    for key in sorted(names):
        if not key.endswith("-"+str(stop)):
            continue
        gamma = GAS[key.split("-")[0]]
        windows = report["cases"][key]["windows"]
        for i in range(0, stop, 6):
            span = f"{i}-{i+6}"
            for rate in ("32", "64"):
                rows = [windows[f"{j}-{j+1}"]["samples"][rate] for j in range(i, i+6)]
                require(rows[0]["start"] == i, "mislabelled interval")
                out[f"{key}/{span}/{rate}"] = segment(rows, windows[span]["samples"][rate], gamma)
    return out


def review():
    stop = max(n for n in (6, 12, 18) if (HERE/f"through-{n}.json").exists())
    raw = (HERE/f"through-{stop}.json").read_bytes()
    report = json.loads(raw)
    require(report["through"] == stop, "changed release")
    return dict(through=stop, decision_sha256=sha256(raw).hexdigest(),
                numerical=report["numerical"], transport=report["transport"], rows=reduce_cases(report))


if __name__ == "__main__":
    print(json.dumps(review(), sort_keys=True, indent=2, allow_nan=False))
