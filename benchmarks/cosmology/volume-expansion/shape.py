#!/usr/bin/env python3
"""Compare translation and width work for the eight one-axis volume histories."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path

import assignment as cic
import review as v


TOL = 1e-14


def spectral_x(green, mass):
    """Use the derivative only on x. The Poisson kernel retains all Nyquist terms."""
    n = green.n
    v.require(len(mass) == n**3, "mass mesh")
    freq = [0 if 2*j == n else j if 2*j < n else j-n for j in range(n)]
    modes = green.transform(mass, -1)
    g = green.transform([-1j*math.tau*freq[i//(n*n)]*k*z
                         for i, (k, z) in enumerate(zip(green.kernel, modes))], 1)
    v.require(all(math.isfinite(z.real) and abs(z.imag) < TOL for z in g), "real force")
    return [z.real for z in g]


def gather(weights, field):
    return math.fsum(q*field[j] for j, q in weights.items())


def line(field, n, y, z):
    """Contract the two fixed transverse factors of a product stencil."""
    yz = [(j*n+k, u*w) for j, u in y.items() for k, w in z.items()]
    return [math.fsum(field[i*n*n+j]*p for j, p in yz) for i in range(n)]


def integrate(c, dx, width, potential, force):
    """Signed integrals at constant width with all edge crossings explicit."""
    n = len(potential)
    v.require(n == len(force) and 0 < width <= 1 and abs(dx) < .5, "invalid translation")
    if dx == 0:
        return 0., 0.
    lo, hi = sorted((c, c+dx))
    cuts = {lo, hi}
    for offset in (-width/2, width/2):
        for j in range(math.floor((lo+offset)*n), math.ceil((hi+offset)*n)+1):
            root = j/n-offset
            if lo < root < hi:
                cuts.add(root)
    cuts = sorted(cuts)
    gradient, spectral = [], []
    for left, right in zip(cuts, cuts[1:]):
        h = (right-left)/2
        for sign in (-1, 1):
            x = (left+right)/2 + sign*h/math.sqrt(3)
            ends = [gather(cic.hats(x+t, 0, n), potential) for t in (-width/2, width/2)]
            gradient.append(h*(ends[0]-ends[1])/width)
            spectral.append(h*gather(cic.hats(x, width, n), force))
    orientation = 1 if dx > 0 else -1
    return orientation*math.fsum(gradient), orientation*math.fsum(spectral)


def split(c0, c1, w0, w1, potential, force):
    dx = math.remainder(c1-c0, 1.)
    n = len(potential)
    values = [[-gather(cic.hats(c, w, n), potential) for c in (c0, c1)] for w in (w0, w1)]
    move = [end-start for start, end in values]
    shape = [end-start for start, end in zip(*values)]
    paths = [integrate(c0, dx, w, potential, force) for w in (w0, w1)]
    discrepancy = max(abs(p[0]-x) for p, x in zip(paths, move))
    translation = math.fsum(move)/2
    spectral = math.fsum(p[1] for p in paths)/2
    return dict(translation=translation, shape=math.fsum(shape)/2, interaction=move[1]-move[0],
                translate_first=move[0], translate_last=move[1], spectral=spectral,
                spatial=spectral-translation), discrepancy


def snapshot(green, frame):
    record = cic.boundary(green, frame)
    meta, weights, _, _ = record
    grid = cic.deposit(weights["gas"]+weights["dm"], green.n)
    force = spectral_x(green, grid)
    recoil = {k: math.fsum(m*gather(w, force) for m, w in weights[k]) for k in v.SPECIES}
    error = max(abs(x) for x in meta["errors"].values())
    net = math.fsum(recoil.values())
    v.require(max(error, abs(net)) <= TOL, "PM energy or force check")
    return record, force, frame, dict(state=meta["state"], gas=recoil["gas"], dm=recoil["dm"],
                                     net=net, max_energy_error=error)


def interval(n, left, right, expected):
    old, g0, (s0, x, _, f0), _ = left
    new, g1, (s1, y, _, f1), _ = right
    pm = cic.interval(old, new)
    for k in ("pm_closure", "archived_closure", "face_closure"):
        v.near(pm[k], 0., k, TOL)
    v.near(pm["gas_motion"], expected, "previous motion", TOL)
    a, b = s0["a"], s1["a"]
    field = [(u+v)/2 for u, v in zip(g0, g1)]
    phi = [(u+v)/2 for u, v in zip(old[2], new[2])]
    terms, errors = [], []
    for j, (u, w) in enumerate(zip(x["gas"], y["gas"])):
        # Product planes in y and z are stationary in this specific study.
        transverse = []
        for axis, stride in (("y", 3), ("z", 9)):
            centre = (j//stride % 3 + .5)/3
            for r in (u, w):
                for key in (axis, "c"+axis):
                    v.near(r[key], centre, "transverse plane", TOL)
            transverse.append(cic.hats(centre, 1/3, n))
        data, err = split(u["cx"], w["cx"], u["width"], w["width"],
                          line(phi, n, *transverse), line(field, n, *transverse))
        errors.append(err)
        weight = (a+b)*(u["mass"]+w["mass"])/4
        row = {k: weight*t for k, t in data.items()}
        dx = math.remainder(w["cx"]-u["cx"], 1.)
        m0, p0 = old[1]["gas"][j]
        m1, p1 = new[1]["gas"][j]
        row["endpoint_pm"] = dx*(a*m0*gather(p0, g0)+b*m1*gather(p1, g1))/2
        row["weighting"] = row["endpoint_pm"]-row["spectral"]
        row["endpoint_all"] = dx*(a*m0*f0["gas"][j]["x"]+b*m1*f1["gas"][j]["x"])/2
        row["inferred_remainder"] = row["endpoint_all"]-row["endpoint_pm"]
        terms.append(row)
    signed = {k: math.fsum(r[k] for r in terms) for k in terms[0]}
    absolute = {k: math.fsum(abs(r[k]) for r in terms) for k in terms[0]}
    closure = math.fsum((signed["translation"], signed["shape"], -pm["gas_motion"]))
    v.require(max(abs(closure), max(errors)) <= TOL, "projection or derivative")
    return dict(signed=signed, cell_l1=absolute, motion=pm["gas_motion"],
                closure=closure, max_derivative_error=max(errors))


def review(directory):
    import numpy as np

    previous = (directory.parent/"assignment.json").read_bytes()
    prior = json.loads(previous, object_pairs_hook=v.unique)
    manifest = (directory/"provenance.json").read_bytes()
    meta = json.loads(manifest, object_pairs_hook=v.unique)
    base = v.review(directory, "expanding")
    v.require(base["passed"] and prior["arithmetic_passed"]
              and prior["revision"] == base["revision"] and prior["manifest"] == sha256(manifest).hexdigest()
              and prior["cases"].keys() == base["cases"].keys(), "missing prerequisite")
    grids = {n: cic.Green(n, np) for n in (30, 33)}
    cases = {}
    for case in v.cases("expanding"):
        key, n = v.name(case), case[2]
        raw = v.receipt(directory, case, meta["runs"][key], base["binary"])
        _, frames = v.read(raw, case)
        earlier = prior["cases"][key]
        v.require(len(earlier["steps"]) == len(frames)-1, "step inventory")
        previous_frame = None
        bounds, steps = [], []
        for i, frame in enumerate(frames):
            curr = snapshot(grids[n], frame)
            v.require(curr[-1]["state"] == earlier["boundaries"][i]["state"], "boundary identity")
            bounds.append(curr[-1])
            if i:
                steps.append(interval(n, previous_frame, curr, earlier["steps"][i-1]["gas_motion"]))
            previous_frame = curr
        totals = {field: {k: math.fsum(s[field][k] for s in steps) for k in steps[0][field]}
                  for field in ("signed", "cell_l1")}
        cases[key] = dict(boundaries=bounds, steps=steps, **totals)
    return dict(arithmetic_passed=True, revision=base["revision"], manifest=prior["manifest"],
                assignment_sha256=sha256(previous).hexdigest(), cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    print(json.dumps(review(parser.parse_args().rows), indent=2, allow_nan=False, sort_keys=True))
