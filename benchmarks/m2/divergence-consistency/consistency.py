"""Measure the consistency of the divergence diagnostics on exact samples."""
import argparse
import json
from pathlib import Path

import numpy as np

from attribution import evaluate
from m2b_o02 import SCALE, analytical
from m2b_periodic_geometry import geometry

OPERATORS = ("cell_ls", "face_mean", "face_limited", "face_unlimited")
SEEDS = (20261122, 2026112701, 2026112702)
SIZES = (8, 16, 32, 64)
DECAY = {8: 1., 16: 1., 32: .7, 64: .45}


def controls(points, truth, n):
    """Fields with a known error, using the same samples as the exact field."""
    noise = np.random.default_rng(n).standard_normal(points.shape)
    error = SCALE*(np.sin(SCALE*points) + noise)
    return {"second order": truth + error/n**2, "first order": truth + error/n,
            "fixed error": truth + .01*error, "decaying amplitude": DECAY[n]*truth}


def measure(n, seed):
    mesh = geometry(n, bool(seed), seed or SEEDS[0])
    truth = analytical(mesh["cell"])[1]
    fields = controls(mesh["cell"], truth, n)
    values = evaluate(mesh, [truth, *fields.values()])
    volume = mesh["vol"]

    def rms(v):
        return dict(zip(OPERATORS, np.sqrt(np.average(v*v, weights=volume, axis=0)).tolist()))

    signed = float(np.max(np.abs(np.average(values[:, :, 1:], weights=volume, axis=1))))
    return dict(n=n, seed=seed, signed=signed, exact=rms(values[0]),
                controls={name: dict(raw=rms(v), residual=rms(v - values[0]))
                          for name, v in zip(fields, values[1:])})


def falls(rows):
    return all(b[k] < a[k] for a, b in zip(rows, rows[1:]) for k in OPERATORS[:3])


def reduce(rows):
    table = {(r["seed"], r["n"]): r for r in rows}
    if set(table) != {(s, n) for s in (0, *SEEDS) for n in SIZES}:
        raise ValueError("incomplete matrix")
    if max(r["signed"] for r in rows) >= 1e-12*SCALE:
        raise ValueError("signed face sum")
    old = [table[SEEDS[0], n]["exact"]["face_mean"] for n in SIZES[:3]]
    if [round(x, 3) for x in old] != [2.359, 1.802, 1.609]:
        raise ValueError(f"archived face RMS {old}")
    orders = {str(s): {k: [float(np.log2(table[s, n]["exact"][k]/table[s, 2*n]["exact"][k]))
                           for n in SIZES[:3]] for k in OPERATORS} for s in (0, *SEEDS)}
    last = {s: {k: v[-1] for k, v in orders[str(s)].items()} for s in (0, *SEEDS)}
    predictions = dict(
        arithmetic_plateau=all(abs(last[s]["face_mean"]) <= .25 for s in SEEDS),
        affine_first_order=all(last[s][k] >= .8 for s in SEEDS for k in ("cell_ls", "face_unlimited")),
        regular_second_order=last[0]["face_mean"] >= 1.8)
    decisions = {}
    for name in rows[0]["controls"]:
        ladders = [[table[s, n]["controls"][name] for n in SIZES[1:]] for s in SEEDS]
        decisions[name] = dict(expected=name == "second order",
                               paired=[falls([r["residual"] for r in c]) for c in ladders],
                               raw=[falls([r["raw"] for r in c]) for c in ladders])
    exact = [falls([table[s, n]["exact"] for n in SIZES[1:]]) for s in SEEDS]
    return dict(orders=orders, predictions=predictions, decisions=decisions, exact_raw=exact,
                accepted=all(v == d["expected"] for d in decisions.values() for v in d["paired"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--case", type=int, nargs=2, metavar=("N", "SEED"))
    parser.add_argument("--reduce", type=Path)
    args = parser.parse_args()
    if args.case:
        result = measure(*args.case)
    else:
        rows = [json.loads(p.read_text()) for p in sorted(args.reduce.glob("n*.json"))]
        result = dict(cases=rows, **reduce(rows))
    args.output.write_text(json.dumps(result, indent=1, allow_nan=False) + "\n")
