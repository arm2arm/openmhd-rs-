#!/usr/bin/env python3
"""Post hoc sampling sensitivity on the failed six-unit dyadic sheet archive."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path


DECISION = "abb99f6d4af1cdf265965716b1504f0b2e1d1ffe01cb989ee954b14b5635c236"
STRESSES = ("reynolds", "maxwell", "gravity", "viscous")
SHEAR, BETA = 1.5, 20.


def require(ok, label):
    if not ok:
        raise ValueError(label)


def average(values, simpson):
    """Composite average on a uniform grid, including both endpoints."""
    n = len(values)-1
    require(n > 0 and (not simpson or n % 2 == 0) and all(map(math.isfinite, values)),
            "invalid quadrature samples")
    weights = (2, 4) if simpson else (2, 2)
    return math.fsum(x*(1 if i in (0, n) else weights[i % 2])
                     for i, x in enumerate(values)) / ((3 if simpson else 2)*n)


def compare(rows, gamma, prior):
    start, end = rows[0], rows[-1]
    duration = end["t"]-start["t"]
    require(duration in (1, 6) and len(rows) == 16*duration+1
            and all(r["t"] == start["t"]+i/16 for i, r in enumerate(rows)), "sample clock")
    cooling = (end["cooled"]-start["cooled"])/duration
    require(cooling > 0 and math.isfinite(cooling), "cooling")
    # Keep both endpoints fixed. Only sampled pressure and stresses are reweighted.
    storage = math.fsum((end[k]-start[k])/(gamma-1 if k == "pressure" else 1)
                        for k in ("pressure", "kinetic", "magnetic", "potential"))/duration
    blend = end["blend_work"]-start["blend_work"]
    rate = blend/duration
    estimates = {}
    for method in ("trapezoid", "simpson"):
        for stride in (1, 2):
            subset = rows[::stride]
            q = {k: average([r[k] for r in subset], method == "simpson")
                 for k in ("pressure", *STRESSES)}
            power = SHEAR*math.fsum(q[k] for k in STRESSES)
            law = q["pressure"]/((gamma-1)*BETA)
            residual = storage+cooling-power
            q.update(shear_power=power, cooling_law=law, pressure_error=law/cooling-1,
                     residual=residual, residual_over_cooling=residual/cooling,
                     residual_less_blend=residual-rate, residual_less_blend_over_cooling=(residual-rate)/cooling)
            estimates[f"{method}_{16//stride}"] = q

    # Only the registered full-cadence trapezoid has a physical verdict.
    fine = estimates["trapezoid_16"]
    original = dict(start=start["t"], end=end["t"], storage=storage, cooling=cooling,
                    blend_over_cooling=rate/cooling, **{k: fine[k] for k in
                    ("pressure", *STRESSES, "shear_power", "cooling_law", "residual", "residual_over_cooling")})
    for key, x in original.items():
        require(math.isclose(x, prior[key], rel_tol=1e-12, abs_tol=1e-12), "changed original "+key)
    failed = []
    if abs(prior["cooling_law"]/prior["cooling"]-1) >= .001:
        failed.append("pressure")
    if abs(prior["residual"]) >= .1*prior["cooling"]:
        failed.append("energy")
    require(prior["passed"] is (not failed), "changed original verdict")
    for q in estimates.values():
        q["pressure_error_change"] = q["pressure_error"]-fine["pressure_error"]
        q["residual_change_over_cooling"] = (q["residual"]-fine["residual"])/cooling
    return dict(registered_passed=prior["passed"], failed_limits=failed, storage=storage,
                cooling=cooling, blend_work=blend, blend_rate=rate, blend_over_cooling=rate/cooling,
                quadrature=estimates)


def review(directory):
    import dyadic as d

    source = (directory.parent/"through-6.json").read_bytes()
    require(sha256(source).hexdigest() == DECISION, "changed six-unit decision")
    original = json.loads(source)
    replay = d.review(directory, 6)
    require(len(replay["cases"]) == 12 and replay["cases"].keys() == original["cases"].keys()
            and replay["binary"] == original["binary"] and replay["revision"] == original["revision"]
            and all(r["passed"] is False and r["numerical"] is False and r["transport"] is None
                    for r in (original, replay)), "changed experiment or decision")
    jobs = json.loads((directory/"provenance.json").read_bytes())["runs"]
    cases, failures = {}, {"pressure": [], "energy": []}
    for key, result in replay["cases"].items():
        name, mode, cap, _ = key.split("-")
        prior = original["cases"][key]
        lines = d.packet(directory, jobs[key], replay["binary"], name, mode, int(cap), 6)
        rows = [dict(zip(d.o.COLUMNS, d.o.cooled.numbers(line, "ROW", len(d.o.COLUMNS))))
                for line in lines if line.startswith("ROW ")]
        require(len(rows) == 97 and len(result["windows"]) == 7
                and result["windows"].keys() == prior["windows"].keys()
                and result["passed"] is prior["passed"], key+" inventory")
        cases[key] = {}
        for span, window in result["windows"].items():
            a, b = map(int, span.split("-"))
            old = prior["windows"][span]
            require(window["passed"] is old["passed"], key+" "+span+" decision")
            case = compare(rows[16*a:16*b+1], d.fixed.GAMMA[name], old)
            cases[key][span] = case
            for limit in case["failed_limits"]:
                failures[limit].append(key+"/"+span)
    return dict(through=6, decision_sha256=DECISION, binary=replay["binary"], revision=replay["revision"],
                passed=False, numerical=False, transport=None, registered_failures=failures, cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    print(json.dumps(review(parser.parse_args().rows), indent=2, sort_keys=True, allow_nan=False))
