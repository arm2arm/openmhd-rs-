"""Dense fixed-path errors on two complete crossings. The exact profile never drives a trial."""
from collections import Counter
from math import fsum

import balance
from controls import D, U, mixture
from isolated import FIELDS, fraction, local, native_pressures, profile
from material import Layer, budget, candidate, entropy, transfer
from piece import TOL, check, observed, trial

METHODS = ("native", "midpoint", "material")


def actual_profile(pieces, f):
    """Integrate across the union of the exact front and trial edges in mass."""
    def fields(s):
        return 1/s.V, s.u, s.e, s.p

    errors = dict.fromkeys(FIELDS, 0.)
    left = 0.
    for mass, state in pieces:
        down = min(mass, max(0., f-left))
        for weight, exact in ((down, D), (mass-down, U)):
            for field, a, b in zip(FIELDS, fields(state), fields(exact)):
                errors[field] += weight*abs(a-b)
        left += mass
    check(abs(1-left) <= TOL, "material profile")
    return errors


def layer_data(old, new, n, h0, h1, side):
    cells, endpoints = [[], [], []], []
    for i in range(5*n//16+1):
        inside = n//2+side*i
        outside = inside+side
        j = min(inside, outside)
        l0, r0 = (-side*old[z][1] for z in (inside, outside))
        l1, r1 = (-side*new[z][1] for z in (inside, outside))
        l, r = (l0+l1)/2, (r0+r1)/2
        endpoints.append((j, l, r))
        cells[0].append(observed(n*h0[j], n*old[j][2], l0, r0))
        cells[1].append(observed(n*(h0[j]+h1[j])/2, n*(new[j][2]+old[j][2])/2, l, r))
        cells[2].append(observed(n*h1[j], n*new[j][2], l1, r1))
    return cells, endpoints


def fixed_work(pressure, p0, delta_width, old_heat, heat, l, r, dt):
    dp = 0. if pressure is None else pressure-p0
    impulse = dt*dp
    addition = -dp*delta_width
    residual = abs(fsum((l*impulse, -r*impulse, addition)))
    value = heat+addition
    check(residual <= TOL and abs(value+(p0+dp)*delta_width) <= TOL and old_heat+value > 0,
          "opposite impulses")
    return value, dp, residual


def one_frame(n, rate, step, frames, side):
    old, new = frames[step-1], frames[step]
    dt = 1/(8*n*rate)
    h0, h1 = balance.widths(old), balance.widths(new)
    forces = native_pressures(old, new, h0, h1, dt)
    cells, endpoints = layer_data(old, new, n, h0, h1, side)
    errors = {name: dict.fromkeys(FIELDS, 0.) for name in METHODS}
    work, outside = [dict.fromkeys(METHODS, 0.) for _ in range(2)]
    reasons = {name: Counter() for name in METHODS[1:]}
    target, edits = None, []
    peak = 0.
    for i, (j, l, r) in enumerate(endpoints[:-1]):
        start, mid, end = [Layer(v[i], local(v, i)) for v in cells]
        initial, final = budget(start), budget(end)
        p, reason = trial(mid.split, start.gas.V, end.gas.V, start.gas.e)
        material = candidate(start, mid, end)
        pressure = material.raw if material.accepted else None
        reasons["material"][material.reason] += 1
        reasons["midpoint"][reason] += 1
        heat = new[j][2]-old[j][2]
        args = (forces[j], h1[j]-h0[j], old[j][2], heat, l, r, dt)
        m1, d1, e1 = fixed_work(p, *args)
        m2, d2, e2 = fixed_work(pressure, *args)
        peak = max(peak, e1, e2, material.closure, initial["closure"], final["closure"],
                   mid.split.closure)
        if material.accepted:
            total = fsum(a*s.e for a, s in material.parts)
            check(abs(total/n-(old[j][2]+m2)) <= TOL, "component path heat")
        if d1 or d2:
            edits.append(dict(index=i, midpoint=d1, material=d2))
        # From here on the exact solution is used for scoring alone.
        f0, f1 = fraction(step-1, rate, i), fraction(step, rate, i)
        exact = (f1-f0)*(D.e-U.e)/n
        costs = dict(zip(METHODS, (abs(x-exact) for x in (heat, m1, m2))))
        before = profile(end.gas, end.split, f1)
        after = actual_profile(material.parts, f1) if material.accepted else before["split"]
        for name, scores in zip(METHODS, (before["parent"], before["split"], after)):
            work[name] += costs[name]
            if f1 == f0:
                outside[name] += costs[name]
            for k in FIELDS:
                errors[name][k] += scores[k]/n
        if f1 > f0:
            check(target is None, "two intervals crossed")
            measured = {}
            if start.split.supported and end.split.supported:
                measured, closure = transfer(start, end)
                peak = max(peak, closure)
            q = mixture(f1)
            target = dict(index=i, phase=f1, before=initial, after=final, measured=measured,
                          predicted=material.delta, raw=material.raw, pressure=forces[j],
                          exact_material=f1*entropy(D)+(1-f1)*entropy(U),
                          exact_mixed=entropy(q), exact_variance=q.k,
                          reason=dict(material=material.reason, midpoint=reason),
                          changes=dict(material=d2, midpoint=d1), work=costs,
                          exact_heat=exact, native_heat=heat, material_heat=m2, midpoint_heat=m1)
    check(target is not None, "missing crossing")
    return dict(step=step, target=target, edits=edits, peak=peak, reasons=reasons,
                profile=errors, work=work, outside=outside)


def norms(group):
    total = {k: fsum(r["work"][k] for r in group) for k in METHODS}
    away = {k: fsum(r["outside"][k] for r in group) for k in METHODS}
    actual = [r["target"] for r in group]
    target = {k: fsum(r["work"][k] for r in actual) for k in METHODS}
    check(all(abs(total[k]-away[k]-target[k]) <= TOL for k in METHODS), "work decomposition")
    changed = {k: sum(r["changes"][k] != 0 for r in actual) for k in METHODS[1:]}
    offset = {k: Counter(str(edit["index"]-r["target"]["index"]) for r in group
                         for edit in r["edits"] if edit[k]) for k in METHODS[1:]}
    reasons = {k: Counter(r["reason"][k] for r in actual) for k in METHODS[1:]}
    return dict(total=total, outside=away, crossing=target, changed=changed,
                offsets=offset, reasons=reasons)


def entropy_changes(group):
    """Signed material entropy and energy changes. No split means no inferred transfer."""
    rows = [r["target"] for r in group]
    series = [r["after"] for r in rows]
    data = {}
    for branch in ("measured", "predicted"):
        values = {}
        for tag in ("dd", "ud", "du", "uu"):
            records = [r[branch][tag] for r in rows if r[branch] and tag in r[branch]]
            if records:
                values[tag] = dict(count=len(records), losses=sum(r["ds"] < -TOL for r in records),
                                   min_ds=min(r["ds"] for r in records),
                                   max_ds=max(r["ds"] for r in records),
                                   integrated=fsum(r["mass"]*r["ds"] for r in records),
                                   heat=fsum(r["heat"] for r in records),
                                   kinetic=fsum(r["kinetic"] for r in records))
        data[branch] = values
    for name in ("material", "mixed"):
        data[name+"_losses"] = sum(r["after"][name] < r["before"][name]-TOL for r in rows)
    data["supported"] = sum(bool(r["measured"]) for r in rows)
    raw = [r["raw"] for r in rows if r["raw"] is not None]
    data["unfiltered"] = (dict(count=len(raw), min_pressure=min(raw), max_pressure=max(raw))
                          if raw else dict(count=0))
    data["variance"] = dict(peak=max(r["between"]+r["within"] for r in series),
                            peak_between=max(r["between"] for r in series),
                            peak_within=max(r["within"] for r in series),
                            exact_peak=max(r["exact_variance"] for r in rows))
    data["landmarks"] = []
    for r in rows:
        if r["phase"] in (.25, .5, .75, 1.):
            data["landmarks"].append({k: r[k] for k in
                                      ("phase", "after", "exact_material", "exact_mixed",
                                       "exact_variance", "pressure", "raw", "reason")})
    return data


def summarize(rows, n, rate, index):
    count = 4*rate
    check(len(rows) == count and all(r["target"]["index"] == index
                                    and r["target"]["phase"] == (k+1)/count
                                    for k, r in enumerate(rows)), "complete crossing")
    profile_sums = {method: {k: fsum(r["profile"][method][k] for r in rows)
                             for k in FIELDS} for method in METHODS}
    all_reasons = {k: sum((r["reasons"][k] for r in rows), Counter()) for k in METHODS[1:]}
    check(all(sum(v.values()) == count*5*n//16 for v in all_reasons.values()), "cell inventory")
    return dict(index=index, samples=count, peak=max(r["peak"] for r in rows),
                work=norms(rows), quarters=[norms(rows[j:j+rate]) for j in range(0, count, rate)],
                profile=profile_sums, component=entropy_changes(rows), all_reasons=all_reasons)


def measure(n, rate, frames):
    scores, trace = {}, {}
    for key, side in (("plus", 1), ("minus", -1)):
        scores[key], trace[key] = [], []
        for offset in range(2):
            start = n*rate//2+offset*4*rate
            rows = [one_frame(n, rate, k, frames, side) for k in range(start+1, start+4*rate+1)]
            result = summarize(rows, n, rate, n//8+offset)
            trace[key].append(rows)
            scores[key].append(result)
            print(key, result["index"], result["work"]["total"], result["work"]["changed"],
                  result["work"]["reasons"]["material"], flush=True)
    return scores, trace
