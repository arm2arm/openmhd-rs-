"""One autonomous two-volume evolution with native tractions. No oracle in the update."""
from collections import Counter
from dataclasses import asdict, replace
from math import fsum
import sys

import balance
from controls import D, U, mixture
from history import restore
from isolated import FIELDS, fraction, native_pressures
from jump import COUNT, fit, mismatch
from piece import GAMMA, TOL, check, save
from score import actual_profile, fixed_work, layer_data
from solver import Edge, Patch, admissible, advance, edge_change, pressure, profile, traction

METHODS = ("native", "evolved", "guarded", "limited")
PRESSURES = METHODS[2:]


def boundaries(n, side, lo, old, new, faces, forces, dt, start, end):
    """Report a boundary force independently from either incident element."""
    stop = lo+COUNT
    check(0 < lo and stop < len(faces), "missing exterior element")

    def ends(i):
        l = n//2+side*i
        r = l+side
        dl, dr = [-side*(new[k][1]-old[k][1]) for k in (l, r)]
        return traction(forces[min(l, r)], 1/n, dt, dl, dr)

    left = Edge(faces[lo][1], ends(lo-1)[1])
    right = Edge(faces[stop-1][2], ends(stop)[0])
    residual = max(dt*abs(edge.p-p)*max(1., abs(edge.u))
                   for edge, p in ((left, ends(lo)[0]), (right, ends(stop-1)[1])))
    budget = edge_change(left, right, dt)
    errors = [abs(fsum(end[i].moments()[k]-start[i].moments()[k]
                       for i in range(lo, stop))/n-desired) for k, desired in zip((0, 1, 2, 5), budget)]
    peak = max(residual, *errors)
    check(peak <= TOL, f"native boundary budget {peak}")
    return left, right, peak


def mapping(model, layers):
    means, bins, peak = profile(model)
    prefix = [(0., 0., 0.)]
    for i, state in enumerate(means, model.lo):
        a, b = layers[i].moments(), state.moments()
        prefix.append(tuple(x+model.mass*(b[k]-a[k]) for x, k in zip(prefix[-1], (1, 2, 5))))
    peak = max(peak, *(abs(x) for x in prefix[-1]))
    check(peak <= TOL, f"accumulated patch mismatch {peak}")
    return means, bins, dict(edges=prefix), peak


def checkpoint(model):
    return dict(lo=model.lo, position=model.location, boost=model.boost,
                down=asdict(model.down), up=asdict(model.up), parcels=len(model.parcels),
                coefficient=fsum(m*a for m, a in model.parcels))


def transition(n, rate, step, frames, side, prior):
    old, new = frames[step-1], frames[step]
    mass, dt = 1/n, 1/(8*n*rate)
    h0, h1 = balance.widths(old), balance.widths(new)
    forces = native_pressures(old, new, h0, h1, dt)
    (start, _, end), faces = layer_data(old, new, n, h0, h1, side)
    start, end = start[:-1], end[:-1]
    initial = Patch.initial(fit(start), mass) if prior is None else prior
    lo, stop = initial.lo, initial.lo+COUNT
    left, right, boundary = boundaries(n, side, lo, old, new, faces, forces, dt, start, end)
    final, info = advance(initial, left, right, dt)
    check(final.parcels[:-1] == initial.parcels, "persistent entropy")
    before, _, a, peak0 = mapping(initial, start)
    after, bins, b, peak1 = mapping(final, end)
    velocities = [faces[i][1] for i in range(lo, stop)]+[faces[stop-1][2]]
    mismatch_row = mismatch(a, b, velocities)
    totals = dict.fromkeys(METHODS, 0.)
    profiles = {name: dict.fromkeys(FIELDS, 0.) for name in METHODS}
    target, edits, mixed = None, [], []
    pressure_error = 0.
    for i, (here, there) in enumerate(zip(start, end)):
        j, l, r = faces[i]
        heat = new[j][2]-old[j][2]
        guard = limit = there
        method = "outside"
        candidate = trial_heat = limited_heat = heat
        shape = [(1., there)]
        if lo <= i < stop:
            x, y = before[i-lo], after[i-lo]
            shape = bins[i-lo]
            candidate = mass*(y.e-x.e)
            mixed.append(y.e-x.e*(x.V/y.V)**(GAMMA-1))
            p, method, gain = pressure(initial, final, info, i, here, there)
            args = (forces[j], h1[j]-h0[j], old[j][2], heat, l, r, dt)
            trial_heat, dp, residual = fixed_work(p, *args)
            accept = False
            if p is not None:
                check(abs(trial_heat-mass*gain) <= TOL, "guarded heat")
                guard = replace(there, e=here.e+trial_heat/mass)
                check(guard.e >= here.e*(here.V/there.V)**(GAMMA-1)-TOL, "guarded entropy")
                accept = admissible(there, guard, shape)
                if accept:
                    limit = guard
            limited_heat, limited_dp, limited_residual = fixed_work(p if accept else None, *args)
            pressure_error = max(pressure_error, residual, limited_residual)
            if method != "outside":
                edits.append(dict(index=i, status=method, guarded=dp, limited=limited_dp,
                                  pressure=p, predicted=mass*gain, projected=candidate,
                                  guarded_work=trial_heat, limited_work=limited_heat, observed=heat))
        # The exact step clock and states first enter here, for scores alone.
        f0, f1 = fraction(step-1, rate, i), fraction(step, rate, i)
        exact = mass*(f1-f0)*(D.e-U.e)
        costs = dict(zip(METHODS, (abs(value-exact)
                                   for value in (heat, candidate, trial_heat, limited_heat))))
        for k in METHODS:
            totals[k] += costs[k]
        for k, q in zip(METHODS, ([(1., there)], shape, [(1., guard)], [(1., limit)])):
            for field, score in actual_profile(q, f1).items():
                profiles[k][field] += mass*score
        if f1 > f0:
            check(target is None and lo <= i < stop, "true interval")
            target = dict(phase=f1, index=i, status=method, error=costs,
                          native=there.k, exact=mixture(f1).k, evolved=after[i-lo].k)
    check(target is not None and pressure_error <= TOL, "crossing ledger")
    return final, dict(step=step, target=target, actual=step/(4*rate), position=final.location,
                       initial=checkpoint(initial), final=checkpoint(final), changes=edits,
                       profile=profiles, total=totals, mismatch=mismatch_row,
                       pressure_error=pressure_error, closure=max(peak0, peak1),
                       measured=boundary, left=asdict(left), right=asdict(right), flux=info,
                       mixed_min=min(mixed), mixed_losses=sum(x < -TOL for x in mixed))


def work(rows):
    total = {k: fsum(r["total"][k] for r in rows) for k in METHODS}
    target = {k: fsum(r["target"]["error"][k] for r in rows) for k in METHODS}
    away = {k: total[k]-target[k] for k in METHODS}
    true = Counter(r["target"]["status"] for r in rows)
    trial = [x for r in rows for x in r["changes"]]
    all_hits = Counter(e["status"] for e in trial)
    changed = {k: Counter(str(q["index"]-r["target"]["index"]) for r in rows for q in r["changes"]
                          if q[k] != 0) for k in PRESSURES}
    return dict(total=total, crossing=target, outside=away, at_target=true, sweeps=all_hits,
                changed=changed)


def summarize(rows, n, rate, index, baseline):
    check(len(rows) == 4*rate and all(r["target"]["index"] == index and
                                     r["target"]["phase"] == (k+1)/(4*rate)
                                     for k, r in enumerate(rows)), "continuous crossing")
    check(all(a["final"] == b["initial"] for a, b in zip(rows, rows[1:])), "state continuity")
    profile_cost = {method: {k: fsum(r["profile"][method][k] for r in rows) for k in FIELDS}
                    for method in METHODS}
    score = work(rows)
    original = max(abs(score["total"]["native"]-baseline["work"]["total"]["native"]),
                   *(abs(profile_cost["native"][k]-baseline["profile"]["native"][k]) for k in FIELDS))
    check(original <= TOL and index == baseline["index"], "archived native scores")
    sharp = rows[2*rate-1]["target"]
    variance = {k: sharp[k] for k in ("native", "exact", "evolved")}
    entropy = {}
    for key in ("up", "average_down", "persistent_down", "swept", "predicted"):
        values = [r["flux"]["entropy"][key] for r in rows]
        entropy[key] = dict(losses=sum(x < -TOL for x in values), minimum=min(values),
                            maximum=max(values), total=fsum(values))
    entropy["mixed"] = dict(losses=sum(r["mixed_losses"] for r in rows),
                            minimum=min(r["mixed_min"] for r in rows))
    jumps = [r["flux"]["entropy"] for r in rows]
    error = [x["swept"]-x["predicted"] for x in jumps]
    mismatch_row = {k: max(r["mismatch"][k] for r in rows)
                    for k in ("volume", "impulse", "power_error")}
    offset = [r["position"]-r["actual"] for r in rows]
    values = [r["flux"]["relative"] for r in rows]
    transfer = {k: fsum(r["flux"][k] for r in rows)
                for k in ("swept", "advected_energy", "pressure_work")}
    return dict(index=index, samples=len(rows), work=score, profile=profile_cost, variance=variance,
                quarters=[work(rows[j:j+rate]) for j in range(0, len(rows), rate)],
                offset=dict(minimum=min(offset), maximum=max(offset), final=offset[-1]),
                kinetic_range=[min(values), max(values)], entropy=entropy, mismatch=mismatch_row,
                original=original, closure=max(r["closure"] for r in rows),
                flux_residual=max(r["flux"]["closure"] for r in rows),
                measured=max(r["measured"] for r in rows),
                boundary=max(r["flux"]["boundary"] for r in rows),
                pressure_error=max(r["pressure_error"] for r in rows),
                transfer=transfer, jump_difference=[min(error), max(error)],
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


def main(tag):
    _, size, cadence = tag.split("-")
    n, rate = int(size), int(cadence)
    frames, baseline, proof = restore(tag, n, rate)
    print("MATCH", tag, proof, flush=True)
    scores, trace = measure(n, rate, frames, baseline)
    save("trace.json", trace)
    save("summary.json", dict(tag=tag, audit=proof, scores=scores))


if __name__ == "__main__":
    main(sys.argv[1])
