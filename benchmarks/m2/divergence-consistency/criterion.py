"""Test the paired divergence criterion on fields with a known error."""
import argparse
import json
from pathlib import Path

import numpy as np

from attribution import evaluate
from m2b_o02 import SCALE
from m2b_periodic_geometry import geometry

OPERATORS = ("cell_ls", "face_mean", "face_limited")
SEEDS = (2026122101, 2026122102, 2026122103)
SIZES = (16, 32, 64)
DECAY = {16: 1., 32: .7, 64: .45}
EXPECTED = {"rough second order": True, "rough order 1.5": False,
            "smooth first order": False, "sparse spikes": False,
            "decaying amplitude": False, "recovering amplitude": True}


def curl(x):
    s, c = np.sin(SCALE*x), np.cos(SCALE*x)
    s2, c2 = np.sin(2*SCALE*x), np.cos(2*SCALE*x)
    return SCALE*np.column_stack((2*s[:, 0]*c2[:, 1],
                                  2*c2[:, 2]*s[:, 1] - c[:, 0]*s2[:, 1],
                                  -s2[:, 2]*c[:, 1]))


def controls(x, truth, n, seed):
    rng = np.random.default_rng((seed, n))
    smooth = SCALE*np.sin(SCALE*x)
    error = smooth + SCALE*rng.standard_normal(x.shape)
    spikes = np.zeros_like(x)
    chosen = rng.choice(len(x), n, replace=False)  # round(N³h²) = N
    spikes[chosen] = SCALE*rng.standard_normal((n, 3))
    return {"rough second order": truth + error/n**2,
            "rough order 1.5": truth + .25*error/n**1.5,
            "smooth first order": truth + smooth/n,
            "sparse spikes": truth + spikes,
            "decaying amplitude": DECAY[n]*truth,
            "recovering amplitude": (1 - 128/n**2)*truth}


def measure(n, seed):
    mesh = geometry(n, True, seed)
    volume = mesh["vol"]
    truth = curl(mesh["cell"])
    fields = controls(mesh["cell"], truth, n, seed)
    values = evaluate(mesh, [truth, *fields.values()])[..., :3]

    def rms(v):
        return dict(zip(OPERATORS, np.sqrt(np.average(v*v, weights=volume, axis=0)).tolist()))

    def l1(v):
        return float(np.average(np.linalg.norm(v, axis=1), weights=volume))

    signed = float(np.max(np.abs(np.average(values[:, :, 1:], weights=volume, axis=1))))
    return dict(n=n, seed=seed, signed=signed, exact=rms(values[0]),
                controls={name: dict(l1=l1(b - truth)/l1(truth), raw=rms(v),
                                     residual=rms(v - values[0]))
                          for (name, b), v in zip(fields.items(), values[1:])})


def order(a, b):
    return float(np.log2(a/b)/2) if a > 0. and b > 0. else None


def falls(rows):
    return all(b[k] < a[k] for a, b in zip(rows, rows[1:]) for k in OPERATORS)


def decide(rows):
    """Accuracy, paired and raw decisions on three successive grids."""
    first, last = rows[0], rows[-1]
    p = order(first["l1"], last["l1"])
    q = {k: order(first["residual"][k], last["residual"][k]) for k in OPERATORS}
    accurate = p is not None and p >= 1.8 and last["l1"] <= .1
    paired = falls([r["residual"] for r in rows]) and all(v is not None and v >= .8 for v in q.values())
    return dict(l1_order=p, residual_orders=q, accurate=accurate, paired=paired,
                joint=accurate and paired, joint_raw=accurate and falls([r["raw"] for r in rows]))


def reduce(rows):
    table = {(r["seed"], r["n"]): r for r in rows}
    if set(table) != {(s, n) for s in SEEDS for n in SIZES}:
        raise ValueError("incomplete matrix")
    if max(r["signed"] for r in rows) >= 1e-12*SCALE:
        raise ValueError("signed face sum")
    plateau = [float(np.log2(table[s, 32]["exact"]["face_mean"]/table[s, 64]["exact"]["face_mean"]))
               for s in SEEDS]
    decisions = {name: [decide([table[s, n]["controls"][name] for n in SIZES]) for s in SEEDS]
                 for name in EXPECTED}
    return dict(arithmetic_orders=plateau, plateau=max(plateau) < .5, decisions=decisions,
                accepted=all(d["joint"] == EXPECTED[k] for k, v in decisions.items() for d in v),
                raw_correct={k: [d["joint_raw"] == EXPECTED[k] for d in v] for k, v in decisions.items()})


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
