"""Split long particle work between gas and particle sources in stored states."""
import json
import math
from points import cic, forces, impulse, shape, near, vector, Q, factors


def fields(green, weights):
    state = {}
    for kind in ("gas", "dm"):
        mass = cic.deposit(weights[kind], green.n)
        field = forces(green, mass)
        on_points = [[shape.gather(w, v) for v in field] for _, w in weights["dm"]]
        state[kind] = green.potential(mass), on_points
    return state


def binding(green, start, end, a, b):
    (w0, x), (w1, y) = start, end
    terms = {}
    for kind in ("gas", "dm"):
        value = cic.changes(w0["dm"], w1["dm"], x[kind][0], y[kind][0], a, b)["motion"]
        if kind == "dm":
            value += (a+b)/2*(green.diagonal(w1["dm"])-green.diagonal(w0["dm"]))
        terms[kind] = value
    return terms


def reduce_case(green, case, run, combined):
    _, states, samples = run
    history = []
    for _, bodies, _ in states:
        w = cic.assignments(bodies, green.n)
        history.append((w, fields(green, w)))
    budgets = []
    for i, (start, end) in enumerate(zip(history, history[1:])):
        k0, _, k1 = factors(case[0], i+1, case[3])
        a, b = states[i][0]["a"], states[i+1][0]["a"]
        terms = binding(green, start, end, a, b)
        pair = [s[0]["u"]-s[0]["short_points"]+s[0]["u_gas"]
                -math.fsum(g["mass"]*phi["phi"] for g, phi in zip(t[1]["gas"], s[1]["gas"]))
                for t, s in zip(states[i:i+2], samples[i:i+2])]
        near(terms["dm"], -(a+b)/2*(pair[1]-pair[0]), "point pair binding", 1e-14)
        row = {}
        for kind in ("gas", "dm"):
            work = []
            for j, k in ((i, k0), (i+1, k1)):
                for body, g, total in zip(states[j][1]["dm"], history[j][1][kind][1], samples[j][1]["dm"]):
                    work.append(impulse(k, body["mass"], vector(body, Q), g, vector(total), j == i))
            row[kind+"_kick"] = math.fsum(work)
            row[kind+"_binding"] = terms[kind]
            row[kind+"_residual"] = row[kind+"_kick"]-terms[kind]
        budgets.append(row)
    result = {k: math.fsum(s[k] for s in budgets) for k in budgets[0]}
    for term, name in (("kick", "kinetic_pm"), ("binding", "binding_pm"), ("residual", "residual_pm")):
        near(combined[name], result["gas_"+term]+result["dm_"+term], "combined "+term, 1e-14)
    return result


if __name__ == "__main__":
    import numpy as np
    import measure
    from cases import label
    green = cic.Green(30, np)
    combined = json.loads((measure.HERE/"points.json").read_bytes())
    report = {}
    for stage in ("reference", "compare"):
        for case, raw in measure.authenticate(stage):
            key = label(case)
            report[key] = reduce_case(green, case, measure.reread(raw, case), combined[key])
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
