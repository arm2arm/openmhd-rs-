"""Integrate signed W1 cleaning increments without changing a local verdict."""
import argparse
import gzip
import json
import math
from pathlib import Path

from archive import TOL, reduce_start
from initial import compare
from replay import require


def totals(changes, increments):
    """Sum per owner. The two alternatives omit only the predictor term named."""
    require(len(changes) > 0 and len(increments) == len(changes), "owner coverage")
    maxima = {}
    for name in ("full", "omit_divergence", "omit_damping"):
        residuals = [math.fsum([delta, *(-v for v in rows[name])])
                     for delta, rows in zip(changes, increments)]
        require(all(map(math.isfinite, residuals)), "nonfinite integrated residual")
        maxima[name] = max(map(abs, residuals))
    return dict(maxima=maxima, full_within_limit=maxima["full"] <= TOL,
                distinguishes={key: maxima[key] > TOL for key in ("omit_divergence", "omit_damping")})


class Accumulator:
    def __init__(self, count):
        self.increments = [dict(full=[], omit_divergence=[], omit_damping=[]) for _ in range(count)]
        self.endpoint = None
        self.steps = 0

    def observe(self, dt, old, end, opening, predicted):
        from scalar import PHI

        start = old[:, PHI]
        if self.endpoint is None:
            require((start == 0.0).all(), "W1 zero initial scalar")
        else:
            require((start == self.endpoint).all(), "disconnected scalar history")
        self.endpoint = end[:, PHI].copy()
        rate = opening[0]
        second, divergence, damping, radius = predicted
        terms = dict(full=second, omit_divergence=-damping/radius, omit_damping=divergence)
        require(len(self.increments) == len(rate) == len(start) == len(self.endpoint), "owner count")
        for key, trial in terms.items():
            require(len(trial) == len(rate), "missing predictor")
            for row, left, right in zip(self.increments, rate, trial):
                row[key].extend((0.5*dt*float(left), 0.5*dt*float(right)))
        self.steps += 1


def measure(directory, packets, label, ordered):
    from review import fit_divergence, intervals, snapshot
    from scalar import PHI

    method, fit = "svd", fit_divergence
    if ordered:
        from ordered import fit_ordered
        method, fit = "ordered", fit_ordered
    case = json.loads((packets/"cases.json").read_bytes())[label]
    require(case["window"] == 1 and case["intervals"] == 256, "registered startup only")
    prior = json.loads(gzip.decompress((packets/(label+"-"+method+".json.gz")).read_bytes()))
    receipt = json.loads((directory/"receipt.json").read_bytes())
    require(prior["record"] == receipt and receipt["matched"] is True and receipt["name"] == label
            and compare(directory, case, label) == receipt["hashes"], "unchanged inputs")
    acc = Accumulator(512)
    with (directory/"native.raw").open("rb") as native, (directory/"predictors.txt").open("rb") as pred:
        native.readline()
        native.readline()
        _, _, _, state, _, t = snapshot(native, 0)
        require(t == 0.0 and (state[:, PHI] == 0.0).all(), "nonzero initial cleaning scalar")
        native.seek(0)
        rows = list(intervals(native, pred, 256, fit, observe=acc.observe))
    require(len(prior["intervals"]) == len(rows) == acc.steps == 256, "incomplete local review")
    for row, before in zip(rows, prior["intervals"]):
        require(row.keys() == before.keys(), "changed local schema")
    changes = [(i, k, row[k], before[k]) for i, (row, before) in enumerate(zip(rows, prior["intervals"]))
               for k in row if row[k] != before[k]]
    if changes:
        fields = sorted({key for _, key, _, _ in changes})
        print(label, method, "changed", len(changes),
              {key: max(abs(x-y) for _, k, x, y in changes if k == key) for key in fields}, flush=True)
        raise ValueError("new local residuals")
    local = reduce_start(rows, 256)
    result = totals(acc.endpoint.tolist(), acc.increments)
    return dict(label=label, method=method, job=receipt["job"], hashes=receipt["hashes"],
                steps=acc.steps, owners=len(acc.increments), tolerance=TOL,
                local=local, cumulative=result, diagnostic_only=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("packets", type=Path)
    cli.add_argument("label")
    cli.add_argument("output", type=Path)
    cli.add_argument("--ordered", action="store_true")
    args = cli.parse_args()
    result = measure(args.directory, args.packets, args.label, args.ordered)
    with args.output.open("x") as f:
        json.dump(result, f, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")
    print(result["label"], result["method"], result["local"]["distinguishes"], result["cumulative"])
