"""Conservative remap, its frozen jump fluxes and a distinct native pressure-only trial."""
from collections import Counter
from dataclasses import asdict, replace
from math import fsum

import balance
from controls import D, U, mixture
from isolated import FIELDS, fraction, native_pressures
from jump import COUNT, entropy_changes, fit, mismatch, pressure, remap, transport
from piece import GAMMA, TOL, check
from score import actual_profile, fixed_work, layer_data

METHODS = ("native", "remap", "frozen", "guarded")
PROFILES = ("native", "remap", "guarded")


def transition(n, rate, step, frames, side, prior):
    old, new = frames[step-1], frames[step]
    mass, dt = 1/n, 1/(8*n*rate)
    h0, h1 = balance.widths(old), balance.widths(new)
    forces = native_pressures(old, new, h0, h1, dt)
    (start, _, end), faces = layer_data(old, new, n, h0, h1, side)
    start, end = start[:-1], end[:-1]
    # The crossing position is measured once, then always advanced through mass.
    initial = fit(start) if prior is None else prior
    moved = initial.advance(dt/mass)
    final = fit(end, moved)
    a, b = remap(start, initial, mass), remap(end, final, mass)
    frozen = transport(initial, moved, mass, dt)
    velocities = [faces[i][1] for i in initial.indexes]+[faces[initial.lo+COUNT-1][2]]
    mismatch_row = mismatch(a, b, velocities)
    peak = max(a["closure"], b["closure"], initial.residual, final.residual, frozen)
    totals = dict.fromkeys(METHODS, 0.)
    profiles = {name: dict.fromkeys(FIELDS, 0.) for name in PROFILES}
    target, edits, mixed = None, [], []
    pressure_error = 0.
    for i, (here, there) in enumerate(zip(start, end)):
        j, l, r = faces[i]
        heat = new[j][2]-old[j][2]
        guard = there
        method = "outside"
        candidate, predicted, trial_heat = heat, heat, heat
        fitted = [(1., there)]
        if i in initial.indexes:
            g = final.g(i)
            fitted = [(g, final.down), (1-g, final.up)]
            x, y = initial.layer(i), final.layer(i)
            candidate = mass*(y.e-x.e)
            mixed.append(y.e-x.e*(x.V/y.V)**(GAMMA-1))
            p, method, gain = pressure(initial, moved, i, here, there)
            predicted = mass*gain
            trial_heat, dp, residual = fixed_work(p, forces[j], h1[j]-h0[j], old[j][2],
                                                   heat, l, r, dt)
            pressure_error = max(pressure_error, residual)
            if p is not None:
                check(abs(trial_heat-predicted) <= TOL, "guarded heat")
                guard = replace(there, e=here.e+trial_heat/mass)
            if method != "outside":
                edits.append(dict(index=i, status=method, delta=dp, pressure=p, frozen=predicted,
                                  projected=candidate, guarded=trial_heat, observed=heat))
        # The reference solution enters only the error scores below.
        f0, f1 = fraction(step-1, rate, i), fraction(step, rate, i)
        exact = mass*(f1-f0)*(D.e-U.e)
        costs = dict(zip(METHODS, (abs(value-exact) for value in (heat, candidate, predicted, trial_heat))))
        for k in METHODS:
            totals[k] += costs[k]
        for k, shape in zip(PROFILES, ([(1., there)], fitted, [(1., guard)])):
            for field, score in actual_profile(shape, f1).items():
                profiles[k][field] += mass*score
        if f1 > f0:
            check(target is None, "two true intervals")
            target = dict(phase=f1, index=i, status=method, error=costs,
                          native=there.k, exact=mixture(f1).k,
                          remap=final.layer(i).k if i in initial.indexes else there.k)
    check(target is not None and pressure_error <= TOL, "crossing ledger")
    return final, dict(step=step, target=target, actual=step/(4*rate), position=final.location,
                       initial=asdict(initial), final=asdict(final), changes=edits, profile=profiles,
                       total=totals, mismatch=mismatch_row, pressure_error=pressure_error,
                       closure=peak, flux_residual=frozen, entropy=entropy_changes(initial, final),
                       mixed_min=min(mixed), mixed_losses=sum(x < -TOL for x in mixed),
                       kinetic=b["kinetic"], heat=b["thermal"])


def work(rows):
    total = {k: fsum(r["total"][k] for r in rows) for k in METHODS}
    target = {k: fsum(r["target"]["error"][k] for r in rows) for k in METHODS}
    away = {k: total[k]-target[k] for k in METHODS}
    true = Counter(r["target"]["status"] for r in rows)
    trial = [x for r in rows for x in r["changes"]]
    all_hits = Counter(e["status"] for e in trial)
    changed = Counter(str(q["index"]-r["target"]["index"]) for r in rows for q in r["changes"]
                      if q["delta"] != 0)
    return dict(total=total, crossing=target, outside=away, at_target=true, sweeps=all_hits,
                changed=changed)


def summarize(rows, n, rate, index, baseline):
    check(len(rows) == 4*rate and all(r["target"]["index"] == index and
                                     r["target"]["phase"] == (k+1)/(4*rate)
                                     for k, r in enumerate(rows)), "continuous crossing")
    profile = {method: {k: fsum(r["profile"][method][k] for r in rows) for k in FIELDS}
               for method in PROFILES}
    score = work(rows)
    original = max(abs(score["total"]["native"]-baseline["work"]["total"]["native"]),
                   *(abs(profile["native"][k]-baseline["profile"]["native"][k]) for k in FIELDS))
    check(original <= TOL and index == baseline["index"], "archived native scores")
    sharp = rows[2*rate-1]["target"]
    variance = {k: sharp[k] for k in ("native", "exact", "remap")}
    entropy = {}
    for key in ("down", "up", "swept"):
        values = [r["entropy"][key] for r in rows]
        entropy[key] = dict(losses=sum(x < -TOL for x in values), minimum=min(values),
                            maximum=max(values))
    entropy["mixed"] = dict(losses=sum(r["mixed_losses"] for r in rows),
                            minimum=min(r["mixed_min"] for r in rows))
    mismatch_row = {k: max(r["mismatch"][k] for r in rows)
                    for k in ("volume", "impulse", "power_error")}
    offset = [r["position"]-r["actual"] for r in rows]
    values = [r["kinetic"] for r in rows]
    return dict(index=index, samples=len(rows), work=score, profile=profile, variance=variance,
                quarters=[work(rows[j:j+rate]) for j in range(0, len(rows), rate)],
                offset=dict(minimum=min(offset), maximum=max(offset), final=offset[-1]),
                kinetic_range=[min(values), max(values)], entropy=entropy, mismatch=mismatch_row,
                original=original, closure=max(r["closure"] for r in rows),
                flux_residual=max(r["flux_residual"] for r in rows),
                pressure_error=max(r["pressure_error"] for r in rows),
                start=rows[0]["initial"], finish=rows[-1]["final"])


def measure(n, rate, frames, baseline):
    scores, trace = {}, {}
    for key, side in (("plus", 1), ("minus", -1)):
        prior = None
        scores[key], trace[key] = [], []
        for offset in range(2):
            start = n*rate//2+offset*4*rate
            packet = []
            for step in range(start+1, start+4*rate+1):
                prior, row = transition(n, rate, step, frames, side, prior)
                packet.append(row)
            result = summarize(packet, n, rate, n//8+offset, baseline[key][offset])
            trace[key].append(packet)
            scores[key].append(result)
            print(key, result["index"], "variance", result["variance"], "work",
                  result["work"]["total"], "applied", result["work"]["changed"], flush=True)
    return scores, trace
