"""Reconstruct the PM work and separate the dark particle residual."""
import json
import math
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).resolve().parents[2]))
import assignment as cic
import shape
from review import dot, near, require, vector, Q, factors


def forces(green, mass):
    """Reuse the independently checked x spectral operator on each axis."""
    n = green.n
    indices = range(n**3)
    result = []
    for axis in range(3):
        def index(i):
            c = [i//(n*n), i//n % n, i % n]
            c[axis], c[0] = c[0], c[axis]
            return n*(n*c[0]+c[1])+c[2]
        order = list(map(index, indices))
        a = shape.spectral_x(green, [mass[i] for i in order])
        result.append([a[i] for i in order])
    return result


def impulse(factor, m, q, field, total, opening):
    sign = 1 if opening else -1
    return factor*m*dot(field, [v+sign*factor*a/2 for v, a in zip(q, total)])


def boundary(green, state, sample):
    s, bodies, _ = state
    f, fields = sample
    before = cic.boundary(green, (s, bodies, f, fields))
    diagnostics, weights, _, _ = before
    energy_error = max(map(abs, diagnostics["errors"].values()))
    near(energy_error, 0., "PM energy replay", 1e-14)
    mass = cic.deposit(weights["gas"]+weights["dm"], green.n)
    g = forces(green, mass)
    net = math.hypot(*(dot(mass, a) for a in g))
    near(net, 0., "PM reciprocity", 2e-11)
    dm = [[shape.gather(w, a) for a in g] for _, w in weights["dm"]]
    return before, dm, net, energy_error


def reduce_case(green, case, data):
    summary, states, samples = data
    history = [boundary(green, s, f) for s, f in zip(states, samples)]
    terms = []
    for i, (left, right) in enumerate(zip(history, history[1:])):
        k0, _, k1 = factors(case[0], i+1, case[3])
        pm, total = [], []
        for j, k in ((i, k0), (i+1, k1)):
            for site, body, field in zip(history[j][1], states[j][1]["dm"], samples[j][1]["dm"]):
                g = vector(field)
                q = vector(body, Q)
                pm.append(impulse(k, body["mass"], q, site, g, j == i))
                total.append(impulse(k, body["mass"], q, g, g, j == i))
        pair = cic.interval(left[0], right[0])
        near(pair["archived_closure"], 0., "PM work replay", 1e-14)
        terms.append(dict(kinetic=math.fsum(total), kinetic_pm=math.fsum(pm),
                          binding_pm=pair["dm_net"], diagonal=pair["diagonal_addback"],
                          geometry_pm=pair["gas_motion"], transfer_pm=pair["gas_transfer"]))
    out = {k: math.fsum(t[k] for t in terms) for k in terms[0]}
    near(out["kinetic"], summary["dm_work"], "particle impulses", 1e-14)
    out.update(residual_pm=out["kinetic_pm"]-out["binding_pm"],
               max_net=max(h[2] for h in history), max_energy_error=max(h[3] for h in history))
    if "work" in summary:
        out["kinetic_short"] = out["kinetic"]-out["kinetic_pm"]
        out["binding_short"] = summary["work"]["point"]-out["binding_pm"]
        out["residual_short"] = out["kinetic_short"]-out["binding_short"]
        near(summary["defect"], out["residual_pm"]+out["residual_short"], "remaining work", 1e-14)
    return out


if __name__ == "__main__":
    import numpy as np
    import measure
    from cases import label
    green = cic.Green(30, np)
    report = {}
    for stage in ("reference", "compare"):
        for case, raw in measure.authenticate(stage):
            report[label(case)] = reduce_case(green, case, measure.reread(raw, case))
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
