"""One independent coupled pressure trial per archived old state. Never feed an endpoint back."""
from collections import Counter
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
import sys

import balance
from audit import bounds, changes, solve
from controls import D, U, mixture
import evaluate
from history import restore
from isolated import FIELDS, fraction
from piece import TOL, check, save
from score import actual_profile, layer_data
from solver import admissible, profile

SIDES = (("plus", 1), ("minus", -1))
METHODS = ("native", "coupled")


def previous_summary(tag):
    digests = json.loads(Path("prior.json").read_bytes())["runs"][tag]
    raw = Path("flux.json").read_bytes()
    check(sha256(raw).hexdigest() == digests["outputs"][tag+".json"], "flux summary")
    return json.loads(raw)["scores"]


def difference(left, right):
    if isinstance(left, dict):
        check(left.keys() == right.keys(), "same score fields")
        return max((difference(left[k], right[k]) for k in left), default=0.)
    if isinstance(left, list):
        check(len(left) == len(right), "score length")
        return max((difference(x, y) for x, y in zip(left, right)), default=0.)
    if isinstance(left, int):
        check(left == right, "matching counts")
    return abs(left-right)


def candidates(n, rate, old, baseline, prior, provisional):
    """The predictor receives provisional solutions of the original implicit equations."""
    proposals = {step: {} for step in old}
    continuity, prior_error = {}, 0.
    for key, side in SIDES:
        model = None
        continuity[key] = []
        for offset in range(2):
            start = n*rate//2+offset*4*rate
            packet = []
            for step in range(start+1, start+4*rate+1):
                pair = {step-1: old[step], step: provisional[step].state}
                model, row = evaluate.transition(n, rate, step, pair, side, model)
                flux = row["flux"]
                check(min(flux["entropy"][k] for k in ("persistent_down", "up", "swept"))
                      >= -TOL, "predictor parcel entropy")
                packet.append(row)
                for change in row["changes"]:
                    if not change["limited"]:
                        continue
                    i = change["index"]
                    j = min(n//2+side*i, n//2+side*(i+1))
                    check(j not in proposals[step], "overlapping shock requests")
                    _, pieces, _ = profile(model)
                    proposals[step][j] = dict(work=change["predicted"], low=flux["low"],
                                              high=flux["high"], index=i, side=side,
                                              parcels=pieces[i-model.lo])
            summary = evaluate.summarize(packet, n, rate, n//8+offset, baseline[key][offset])
            prior_error = max(prior_error, difference(summary, prior[key][offset]))
            check(prior_error <= TOL, "repeated predictor history")
            check(summary["mismatch"]["power_error"] > TOL and summary["entropy"]["mixed"]["losses"]
                  and all(summary["profile"]["guarded"][k] > summary["profile"]["native"][k]+TOL
                          for k in ("heat", "pressure")), "preserved prior failures")
            continuity[key].append(dict(projection_work=summary["mismatch"]["power_error"],
                                        mixed_losses=summary["entropy"]["mixed"]["losses"],
                                        predicted=summary["variance"]["evolved"]))
    return proposals, continuity, prior_error


def endpoints(old, new, n, side):
    cells, _ = layer_data(old, new, n, balance.widths(old), balance.widths(new), side)
    return cells[-1][:-1]


def allowed(trial, native, old, proposals):
    if trial.status != "coupled":
        check(trial.state == native.state, "atomic rejection")
        return trial.status
    # Compare against a separately solved native endpoint. Neither the old
    # recorded future nor the exact shock location is visible to the limiter.
    for item in proposals.values():
        native_gas, new_gas = [endpoints(old, state, len(old), item["side"])[item["index"]]
                               for state in (native.state, trial.state)]
        if not admissible(native_gas, new_gas, item["parcels"]):
            return "profile"
    return "coupled"


def score(n, rate, step, side, old, base, result, requests, decision):
    layers = [endpoints(old, item.state, n, side) for item in (base, result)]
    total = dict.fromkeys(METHODS, 0.)
    profiles = {k: dict.fromkeys(FIELDS, 0.) for k in METHODS}
    target = None
    local = [r["index"] for r in requests.values() if r["side"] == side]
    # The independent exact front and ideal states enter only these scores.
    for i, pair in enumerate(zip(*layers)):
        j = min(n//2+side*i, n//2+side*(i+1))
        f0, f1 = fraction(step-1, rate, i), fraction(step, rate, i)
        exact = (f1-f0)*(D.e-U.e)/n
        costs = {}
        for k, item, state in zip(METHODS, (base, result), pair):
            costs[k] = abs(item.state[j][2]-old[j][2]-exact)
            total[k] += costs[k]
            for field, value in actual_profile([(1., state)], f1).items():
                profiles[k][field] += value/n
        if f1 > f0:
            check(target is None, "two true intervals")
            target = dict(index=i, phase=f1, variance=dict(exact=mixture(f1).k,
                          native=pair[0].k, coupled=pair[1].k), error=costs)
    check(target is not None, "true crossing")
    return dict(step=step, target=target, profile=profiles, total=total,
                requested=[str(i-target["index"]) for i in local], decision=decision)


def work(packet):
    total = {k: fsum(row["total"][k] for row in packet) for k in METHODS}
    true = {k: fsum(row["target"]["error"][k] for row in packet) for k in METHODS}
    outside = {k: total[k]-true[k] for k in METHODS}
    corrected = Counter(i for r in packet if r["decision"] == "coupled" for i in r["requested"])
    return dict(total=total, crossing=true, outside=outside, corrected=corrected,
                requested=Counter(i for r in packet for i in r["requested"]),
                status=Counter(r["decision"] for r in packet))


def summary(packet, rate, index, original, predictor):
    check(len(packet) == 4*rate and all(r["target"]["index"] == index and
          r["target"]["phase"] == (k+1)/(4*rate) for k, r in enumerate(packet)), "coverage")
    profile_cost = {method: {k: fsum(r["profile"][method][k] for r in packet) for k in FIELDS}
                    for method in METHODS}
    totals = work(packet)
    check(abs(totals["total"]["native"]-original["work"]["total"]["native"]) <= TOL
          and difference(profile_cost["native"], original["profile"]["native"]) <= TOL,
          "reproduced native scores")
    return dict(index=index, samples=len(packet), work=totals, profile=profile_cost,
                variance=packet[2*rate-1]["target"]["variance"], predictor=predictor,
                quarters=[work(packet[j:j+rate]) for j in range(0, len(packet), rate)])


def checks(rows):
    def maxima(name):
        return {key: max(row[name][key] for row in rows) for key in rows[0][name]}

    def aggregate(kind):
        values = [r[kind] for r in rows]
        return dict(residual={k: max(a["residual"][k] for a in values)
                              for k in values[0]["residual"]},
                    peak={k: max(a[k] for a in values) for k in ("iterations", "delta", "reflection")},
                    minimum={k: min(a[k] for a in values)
                             for k in ("min_width", "min_pressure", "min_internal", "min_ratio")})
    return dict(native=aggregate("native"), trial=aggregate("trial"), change=maxima("change"),
                status=Counter(row["status"] for row in rows),
                trial_status=Counter(row["rust"] for row in rows))


def main(tag):
    _, size, cadence = tag.split("-")
    n, rate = int(size), int(cadence)
    frames, baseline, proof = restore(tag, n, rate)
    print("MATCH", tag, proof, flush=True)
    old = {s: frames[s-1] for s in range(min(frames)+1, max(frames)+1)}
    dt = 1/(8*n*rate)
    native = solve(n, rate, old, {})
    proof["endpoint"] = max(abs(x-y) for step, result in native.items()
                            for a, b in zip(frames[step], result.state) for x, y in zip(a, b))
    check(proof["endpoint"] <= TOL, "native step reproduction")
    oracle = {step: bounds(old[step], native[step], dt, {}) for step in old}
    requests, predictor, proof["repeat"] = candidates(n, rate, old, baseline, previous_summary(tag),
                                                     native)
    print("REPRODUCED", proof["endpoint"], proof["repeat"], "requests",
          sum(len(x) for x in requests.values()), flush=True)
    trials = solve(n, rate, old, requests)
    trace = []
    for step, state in old.items():
        trial, base, active = trials[step], native[step], requests[step]
        audit, initial = oracle[step]
        trial_audit, proposed = bounds(state, trial, dt, active)
        change = changes(base, trial, initial, proposed, dt)
        status = allowed(trial, base, state, active)
        result = trial if status == "coupled" else base
        local = {key: score(n, rate, step, side, state, base, result, active, status)
                 for key, side in SIDES}
        requests_log = {str(i): {k: v for k, v in r.items() if k != "parcels"}
                        for i, r in active.items()}
        trace.append(dict(step=step, status=status, rust=trial.status, requests=requests_log,
                          native=audit, trial=trial_audit, change=change, **local))
    scores = {}
    for key, _ in SIDES:
        scores[key] = []
        for offset in range(2):
            first = offset*4*rate
            packet = [r[key] for r in trace[first:first+4*rate]]
            row = summary(packet, rate, n//8+offset, baseline[key][offset], predictor[key][offset])
            scores[key].append(row)
            print(key, row["index"], "variance", row["variance"], "work", row["work"]["total"],
                  "accepted", row["work"]["corrected"], flush=True)
    totals = checks(trace)
    print("SOLVES", totals["status"], totals["change"], flush=True)
    save("trace.json", trace)
    save("summary.json", dict(tag=tag, audit=proof, checks=totals, scores=scores))


if __name__ == "__main__":
    main(sys.argv[1])
