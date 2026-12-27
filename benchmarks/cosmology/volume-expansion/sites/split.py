#!/usr/bin/env python3
"""Rebuild both gas assignments and isolate their effects on the measured force."""
import argparse
import json
import math
from pathlib import Path

import compare_sites as c
import assignment as a


v = c.v
TOL = 1e-12


def spectral(green, mass):
    n = green.n
    v.require(len(mass) == n**3, "grid size")
    wave = [math.tau*(i if 2*i < n else 0 if 2*i == n else i-n) for i in range(n)]
    phi = [z*k for z, k in zip(green.transform(mass, -1), green.kernel)]
    axes = []
    for stride in (n*n, n, 1):
        coeff = [-1j*wave[j//stride % n]*z for j, z in enumerate(phi)]
        axes.append([x.real for x in green.transform(coeff, 1)])
    return axes


def gather(row, field):
    return tuple(math.fsum(w*axis[j] for j, w in row.items()) for axis in field)


def terms(w, u, f, h):
    """Average both paths around the four choices of deposit and gather."""
    wf, wh, uf, uh = gather(w, f), gather(w, h), gather(u, f), gather(u, h)
    deposit = tuple(((b-a)+(d-c))/2 for a, b, c, d in zip(wf, wh, uf, uh))
    collect = tuple(((c-a)+(d-b))/2 for a, b, c, d in zip(wf, wh, uf, uh))
    return deposit, collect, v.delta(uh, wf)


def summary(rows):
    v.require(rows and all(math.isfinite(m) and m > 0 for m, *_ in rows), "positive masses")
    mass = math.fsum(r[0] for r in rows)

    def inner(i, j):
        return math.fsum(r[0]*v.dot(r[i], r[j]) for r in rows)/mass

    e2 = inner(3, 3)
    direct = max(v.norm(v.delta(t, recorded)) for _, _, _, t, recorded in rows)
    split = max(v.norm(v.delta(v.delta(t, d), g)) for _, d, g, t, _ in rows)
    return dict(deposit_rms=math.sqrt(inner(1, 1)), gather_rms=math.sqrt(inner(2, 2)),
                total_rms=math.sqrt(e2), twice_cross=2*inner(1, 2),
                deposit_fraction=inner(1, 3)/e2 if e2 else None,
                maximum_replay_error=direct, maximum_split_error=split)


def boundary(green, initial, frame, kick):
    import fan
    state, bodies, _, _ = frame
    (_, base), _, samples, _ = kick
    original = a.assignments(bodies, green.n)
    dm = original["dm"]
    f = spectral(green, a.deposit(original["gas"]+dm, green.n))
    variants = {}
    for name, (header, field) in samples.items():
        gas = fan.assignments(bodies["gas"], initial, header["level"],
                              header["policy"] == "retained", green.n)
        sampled = dict(gas=gas, dm=dm)
        h = spectral(green, a.deposit(gas+dm, green.n))
        record = {}
        for s in v.SPECIES:
            rows = []
            v.require(len(original[s]) == len(sampled[s]) == len(field[s]) == len(base[s]) == v.N,
                      "incomplete owner table")
            for (m, w), (other, u), new, old in zip(original[s], sampled[s], field[s], base[s]):
                v.require(m == other, "changed mass")
                rows.append((m, *terms(w, u, f, h), v.delta(v.vector(new), v.vector(old))))
            record[s] = summary(rows)
        v.require(record["dm"]["gather_rms"] == 0., "unchanged particle gather")
        variants[name] = record
    return dict(step=state["i"], state=state["sha"], variants=variants)


def review(directory):
    import numpy as np
    report = c.review(directory, "expanding")
    meta = json.loads((directory/"provenance.json").read_bytes(), object_pairs_hook=v.unique)
    green = a.Green(30, np)
    cases, residuals = {}, []
    for regime in c.REGIMES:
        for option in (c.BASE, *c.SAMPLES):
            case = (regime, *option)
            name = c.label(case)
            raw = c.receipt(directory, case, meta["runs"][name], report["binary"])
            (_, frames), kicks = c.Records(raw).history(regime, option)
            unique = [kicks[0], *kicks[1::2]]
            v.require(len(frames) == len(unique) == 5, "boundary count")
            cases[name] = [boundary(green, frames[0][1]["gas"], x, k) for x, k in zip(frames, unique)]
            for row in cases[name]:
                for sample in row["variants"].values():
                    for species in sample.values():
                        residuals.extend((species["maximum_replay_error"], species["maximum_split_error"]))
    v.require(len(residuals) == 480, "force inventory")
    return dict(manifest=report["manifest"], binary=report["binary"], cases=cases,
                tolerance=TOL, maximum_error=max(residuals), arithmetic_passed=max(residuals) <= TOL,
                original_sampling_passed=report["sampling_passed"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    result = review(parser.parse_args().rows)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    raise SystemExit(0 if result["arithmetic_passed"] else 1)
