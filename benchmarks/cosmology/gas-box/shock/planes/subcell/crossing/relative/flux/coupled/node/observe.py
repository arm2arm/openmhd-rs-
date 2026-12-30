"""One internal material node. Reference and previous trial enter only after prediction."""
from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
import sys

import audit
from controls import D, U, mixture
import couple
import evaluate
from history import restore
from isolated import FIELDS, fraction
from piece import TOL, check, save
from score import actual_profile
from solver import admissible, profile
import split

METHODS = ("native", "raw", "accepted")
PROFILES = ("native", "raw", "raw_pieces", "accepted", "accepted_pieces")


def previous(tag):
    """Repeat the measured one-segment experiment on the same release executable."""
    expected = Path("coupled.json").read_bytes()
    receipt = json.loads(Path("coupled_jobs.json").read_bytes())["runs"][tag]
    check(sha256(expected).hexdigest() == receipt["outputs"][tag+".json"], "coupled reference")
    couple.main(tag)
    measured = json.loads(Path("summary.json").read_bytes())
    original = json.loads(expected)
    check(measured["tag"] == tag and measured["audit"] == original["audit"], "original observer")
    error = max(couple.difference(measured[key], original[key]) for key in ("scores", "checks"))
    check(error <= TOL, "previous experiment")
    Path("summary.json").unlink()
    Path("trace.json").unlink()
    return measured, error


def requests(n, rate, old, baseline):
    result = {k: {} for k in old}
    for _, side in couple.SIDES:
        model = None
        for step, cells in old.items():
            pair = {step-1: cells, step: baseline[step].state}
            model, row = evaluate.transition(n, rate, step, pair, side, model)
            _, bins, _ = profile(model)
            for change in row["changes"]:
                i = change["index"]
                j = min(n//2+side*i, n//2+side*(i+1))
                check(j not in result[step] and change["predicted"] > 0, "positive swept mass")
                result[step][j] = dict(work=change["predicted"] if change["limited"] else 0.,
                                      low=row["flux"]["low"], high=row["flux"]["high"],
                                      index=i, side=side, parcels=bins[i-model.lo])
    return result


def orient(layer, side):
    parent, children, outer, inner, _ = layer
    if side < 0:
        children = children[::-1]
    return (replace(parent, u=-side*parent.u),
            [(w, replace(s, u=-side*s.u)) for w, s in children], outer, inner)


def cost(children, parcels, field):
    left = 0.
    contributions = []
    for weight, gas in children:
        start = 0.
        for size, predicted in parcels:
            overlap = min(left+weight, start+size)-max(left, start)
            if overlap > 0:
                contributions.append(overlap*abs(getattr(gas, field)-getattr(predicted, field)))
            start += size
        check(abs(start-1) <= TOL, "parcel masses")
        left += weight
    check(abs(left-1) <= TOL, "layer mass")
    return fsum(contributions)


def guard(native, raw, targets):
    failures = set()
    for j, r in targets.items():
        before = native[j][0]
        parent, children, _, _ = orient(raw[j], r["side"])
        if not admissible(before, parent, r["parcels"]):
            failures.add("parent")
        for field in ("e", "p"):
            if cost(children, r["parcels"], field) > cost([(1., before)], r["parcels"], field):
                failures.add("child_"+field)
    return "+".join(sorted(failures)) if failures else "accepted"


def scores(n, rate, step, side, old, native, raw, targets, status):
    total = dict.fromkeys(METHODS, 0.)
    profiles = {k: dict.fromkeys(FIELDS, 0.) for k in PROFILES}
    target = None
    local = [r["index"] for r in targets.values() if r["side"] == side]
    requested = [r["index"] for r in targets.values() if r["side"] == side and r["work"]]
    for i in range(5*n//16):
        j = min(n//2+side*i, n//2+side*(i+1))
        a = orient(native[j], side)
        b = orient(raw[j], side)
        c = b if status == "accepted" else a
        f0, f1 = fraction(step-1, rate, i), fraction(step, rate, i)
        exact = (f1-f0)*(D.e-U.e)/n
        costs = {}
        for key, row in zip(METHODS, (a, b, c)):
            value = row[0].e/n-old[j][2]
            costs[key] = abs(value-exact)
            total[key] += costs[key]
        shapes = (a[1], [(1., b[0])], b[1], [(1., c[0])], c[1])
        for key, shape in zip(PROFILES, shapes):
            for field, value in actual_profile(shape, f1).items():
                profiles[key][field] += value/n
        if f1 > f0:
            check(target is None, "two true intervals")
            var = dict(exact=mixture(f1).k, native=a[0].k, raw=b[0].k, accepted=c[0].k,
                       raw_outer=b[2], raw_inner=b[3], accepted_outer=c[2], accepted_inner=c[3])
            target = dict(index=i, phase=f1, variance=var, error=costs)
    check(target is not None, "true interval")
    return dict(total=total, profile=profiles, target=target, status=status,
                swept=[str(i-target["index"]) for i in local],
                requested=[str(i-target["index"]) for i in requested])


def work(packet):
    total = {k: fsum(r["total"][k] for r in packet) for k in METHODS}
    crossing = {k: fsum(r["target"]["error"][k] for r in packet) for k in METHODS}
    outside = {k: total[k]-crossing[k] for k in METHODS}
    return dict(total=total, crossing=crossing, outside=outside,
                swept=Counter(i for r in packet for i in r["swept"]),
                requested=Counter(i for r in packet for i in r["requested"]),
                split=Counter(i for r in packet if r["status"] == "accepted" for i in r["swept"]),
                corrected=Counter(i for r in packet if r["status"] == "accepted"
                                  for i in r["requested"]),
                status=Counter(r["status"] for r in packet))


def summary(packet, rate, index, former):
    check(len(packet) == 4*rate and all(r["target"]["index"] == index and
          r["target"]["phase"] == (k+1)/(4*rate) for k, r in enumerate(packet)), "coverage")
    profile_cost = {method: {k: fsum(r["profile"][method][k] for r in packet) for k in FIELDS}
                    for method in PROFILES}
    totals = work(packet)
    check(abs(totals["total"]["native"]-former["work"]["total"]["native"]) <= TOL
          and couple.difference(profile_cost["native"], former["profile"]["native"]) <= TOL,
          "reproduced native scores")
    check(totals["requested"] == former["work"]["requested"], "same work requests")
    return dict(index=index, samples=len(packet), work=totals, profile=profile_cost,
                variance=packet[2*rate-1]["target"]["variance"],
                quarters=[work(packet[j:j+rate]) for j in range(0, len(packet), rate)],
                previous=dict(variance=former["variance"], velocity=former["profile"]["coupled"]["velocity"],
                              work=former["work"]["total"]["coupled"]))


def collect(trace):
    data = [row["audit"] for row in trace if row["audit"]]
    check(data, "no solved endpoints")
    return dict(errors={k: max(a["errors"][k] for a in data) for k in data[0]["errors"]},
                maximum={k: max(a[k] for a in data) for k in ("iterations", "delta", "reflection")},
                minimum={k: min(a[k] for a in data) for k in ("min_width", "min_pressure", "min_heat")},
                statuses=Counter(r["status"] for r in trace), solved=len(data))


def main(tag):
    _, size, cadence = tag.split("-")
    n, rate = int(size), int(cadence)
    earlier, prior_error = previous(tag)
    frames, _, proof = restore(tag, n, rate)
    proof["coupled"] = prior_error
    old = {s: frames[s-1] for s in range(min(frames)+1, max(frames)+1)}
    dt = 1/(8*n*rate)
    baseline = audit.solve(n, rate, old, {})
    targets = requests(n, rate, old, baseline)
    print("SPLIT", tag, "one-segment repeat", prior_error, flush=True)
    trials = split.solve(n, rate, old, targets)
    trace = []
    for step, cells in old.items():
        native = split.combined(baseline[step].state)
        trial, active = trials[step], targets[step]
        if isinstance(trial, str):
            raw, row, status = native, None, trial
        else:
            raw, row = split.check_mesh(cells, trial, active, dt)
            status = guard(native, raw, active)
        pair = {key: scores(n, rate, step, side, cells, native, raw, active, status)
                for key, side in couple.SIDES}
        trace.append(dict(step=step, audit=row, status=status, **pair))
    stats = collect(trace)
    print("ADMISSION", stats, flush=True)
    results = {}
    for key, _ in couple.SIDES:
        results[key] = []
        for offset in range(2):
            first = offset*4*rate
            packet = [r[key] for r in trace[first:first+4*rate]]
            row = summary(packet, rate, n//8+offset, earlier["scores"][key][offset])
            results[key].append(row)
            print(key, row["index"], "variance", row["variance"], "work", row["work"]["total"],
                  "accepted", row["work"]["split"], flush=True)
    save("trace.json", trace)
    save("summary.json", dict(tag=tag, audit=proof, checks=stats, scores=results))


if __name__ == "__main__":
    main(sys.argv[1])
