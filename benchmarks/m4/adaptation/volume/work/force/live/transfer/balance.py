"""Audit periodic entropy and the uniform part of swept gas on frozen live paths."""
import json
import lzma
from math import fsum, isfinite, log, log1p

from transfer import (DEFAULT, H, LEVELS, METHODS, budget, gather, hydro, pressure,
                      require, sha, source, sources, split, unpack)
from spectral import deposit


def entropy(gas):
    # All logarithms use the same fixed code units. The additive constant
    # cancels for a conserved mass in a periodic domain.
    require(gas and all(isfinite(x) and x > 0 for g in gas for x in (g[0], g[8], g[9])),
            "invalid gas state")
    mass = fsum(g[0] for g in gas)
    return fsum(g[0]*(log(g[9])-(5/3)*log(g[0]/g[8])) for g in gas)/mass


def entropy_trial(audit, gas, magnetic, correction, mass):
    trial, terms = [], []
    for row, field, delta in zip(gas, magnetic, correction, strict=True):
        cell = row.copy()
        cell[4] -= delta
        cell[9] = pressure(cell, field[3:])
        trial.append(cell)
        change = -(5/3-1)*delta/row[8]
        require(change > -row[9], "trial pressure")
        terms.append(row[0]*log1p(change/row[9]))
    value = entropy(trial)
    audit.check("log pressure increment", [value-entropy(gas)-fsum(terms)/mass])
    return value


def partition(audit, rows, gas):
    # The CIC basis integrates to 1/512 per node in a unit cube.
    grid = deposit(rows, [g[8] for g in gas])
    audit.check("volume partition", [512*x-1 for x in grid])


def uniform(audit, a, b, qa, qb, field, faces, rho, terms):
    lo = [gather(row, field) for row in qa["rows"]]
    hi = [gather(row, field) for row in qb["rows"]]
    psi = budget.average(lo, hi)
    moved, rest, shape, difference = [], [], [], []
    for (i, j, *_), (sweep, flux, _) in faces.items():
        # Positive sweep grows the lower owner's volume. Flux leaves it.
        moved.append(-rho*sweep*(psi[j]-psi[i]))
        rest.append((flux[0]+rho*sweep)*(psi[j]-psi[i]))
    for g0, g1, p0, p1 in zip(a["gas"], b["gas"], lo, hi, strict=True):
        base = rho*.5*(g0[8]+g1[8])
        shape.append(base*(p1-p0))
        difference.append((.5*(g0[0]+g1[0])-base)*(p1-p0))
    sweep, flux, volume, contrast = map(fsum, (moved, rest, shape, difference))
    audit.check("uniform background", [sweep+volume, sweep+flux-terms["stable"]-terms["changed"],
                                       volume+contrast-terms["shape"],
                                       terms["work"]+flux+contrast-terms["residual"]])
    return dict(sweep=sweep, uniform_shape=volume, remaining_mass=flux, remaining_shape=contrast)


def measure(text, method, level):
    parent, samples, _ = budget.catalogue(method, level)
    _, blocks = split(text, method, level)
    key = f"{method}-{level}"
    data, checks = sources()
    rows = iter(data[key].splitlines())
    prior = budget.prior_rows()
    audit = budget.Audit()
    intervals = []
    initial = last = entropy(samples[0]["gas"])
    mass = fsum(g[0] for g in samples[0]["gas"])
    for i, (block, ref) in enumerate(zip(blocks, checks[key]["intervals"], strict=True)):
        field, faces, _, _, rec = unpack(block, i, level, parent["histories"][-1])
        a, b = samples[2*i:2*i+2]
        qa = budget.parse(rows, a["epoch"], prior)
        qb = budget.parse(rows, b["epoch"], prior)
        gas = hydro(audit, a, b, H/level, field, faces)
        for frame, q in ((a, qa), (b, qb)):
            audit.check("mass", [fsum(g[0] for g in frame["gas"])-mass])
            partition(audit, q["rows"], frame["gas"])
        _, _, g0, d0 = audit.solve(a, qa, method)
        _, _, g1, d1 = audit.solve(b, qb, method)
        parts = []
        record = {"contact": rec["contact"]}
        for tag, x, y, offset in (("gg", g0, g1, 1), ("gd", d0, d1, 4)):
            potential = budget.average(x, y)
            change, terms = source(audit, a, b, H/level, qa, qb, potential, faces, tag, ref, offset)
            record[tag] = uniform(audit, a, b, qa, qb, potential, faces, mass, terms)
            parts.append(change)
        start = entropy(a["gas"])
        audit.check("entropy continuity", [start-last])
        last = entropy(gas)
        trial = entropy_trial(audit, gas, field, map(fsum, zip(*parts, strict=True)), mass)
        record.update(original=last-start, adjusted=trial-start)
        intervals.append(record)
    require(next(rows, None) is None, "trailing sources")
    totals = {}
    for tag in ("original", "adjusted"):
        totals[tag] = fsum(r[tag] for r in intervals)
        totals[tag+"_decreases"] = sum(r[tag] < -1e-10 for r in intervals)
    audit.check("telescoping", [last-initial-totals["original"]])
    for tag in ("gg", "gd"):
        totals[tag] = {k: fsum(r[tag][k] for r in intervals) for k in intervals[0][tag]}
    return dict(intervals=intervals, totals=totals, errors=audit.errors)


def replay():
    raw = (DEFAULT/"transfers.json.xz").read_bytes()
    require(sha(raw) == "fc531562375d5d7a8fc117a607b8e90d650ecf20be03c08a563002febd25a411", "frozen archive")
    runs = json.loads(lzma.decompress(raw))["runs"]
    return {f"{m}-{n}": measure(runs[f"{m}-{n}"], m, n) for n in LEVELS for m in METHODS}


if __name__ == "__main__":
    print(json.dumps(replay(), sort_keys=True, indent=2, allow_nan=False))
