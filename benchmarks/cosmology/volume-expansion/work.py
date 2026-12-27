#!/usr/bin/env python3
"""Separate impulse, face and control-volume work without editing the trajectories."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path

import review as v


TOL = 1e-14
CENTRE = ("cx", "cy", "cz")
LABELS = ("gas", "mixed", "dm")
PATHS = ("centroid", "generator")


def matched(*rows):
    v.require(len({len(x) for x in rows}) == 1 and len(rows[0]) > 0, "unequal row counts")
    return zip(*rows)


def binding(bodies, fields, total, gas):
    def derivative(species):
        return math.fsum(b["mass"]*f["phi"] for b, f in matched(bodies[species], fields[species]))

    mixed = derivative("gas")-2*gas
    dm = (derivative("dm")-mixed)/2
    v.near(math.fsum((gas, mixed, dm)), total, "binding terms", TOL)
    return dict(gas=gas, mixed=mixed, dm=dm)


def path(start, end, opening, closing, a, b, coords):
    rows = []
    for first, last, f, g in matched(start, end, opening, closing):
        v.require(first["id"] == last["id"] == f["id"] == g["id"], "body identity")
        dx = [math.remainder(last[k]-first[k], 1.) for k in coords]
        v.require(all(abs(x) < 0.5 for x in dx), "ambiguous displacement")
        force = [(a*first["mass"]*f[k] + b*last["mass"]*g[k])/2 for k in v.XYZ]
        rows.append(v.dot(force, dx))
    return math.fsum(rows), math.fsum(map(abs, rows))


def transported(start, end, opening, closing, a, b):
    return -math.fsum((a*f["phi"]+b*g["phi"])*(y["mass"]-x["mass"])/2
                      for x, y, f, g in matched(start, end, opening, closing))


def parts(gas, dm, face, centroid, point, mechanical, binding_change, defect):
    values = dict(mechanical=mechanical, gas_path=gas-face-centroid, dm_path=dm-point,
                  binding_path=math.fsum((face, centroid, point, binding_change)))
    v.near(math.fsum(values.values()), defect, "decomposition", TOL)
    return values


def kick_terms(particles, opening, closing, a, b, step):
    k0, k1, drift = (step[k] for k in ("k0", "k1", "drift"))
    expansion, curvature = [], []
    for p, f, g in matched(particles, opening, closing):
        v.require(p["id"] == f["id"] == g["id"], "particle identity")
        u, w = v.vector(f), v.vector(g)
        half = [q+k0*x for q, x in zip(v.vector(p, v.Q), u)]
        delta = [(k0-a*drift/2)*x+(k1-b*drift/2)*y for x, y in zip(u, w)]
        expansion.append(p["mass"]*v.dot(half, delta))
        curvature.append(p["mass"]*(k1**2*v.dot(w, w)-k0**2*v.dot(u, u))/2)
    return math.fsum(expansion), math.fsum(curvature)


def interval(step, previous, following):
    left, x, f0, g = previous
    right, y, f1, h = following
    a, b = left["a"], right["a"]
    m = (a+b)/2
    v.require(right["i"] == step["i"] == left["i"]+1, "step sequence")
    terms0 = binding(x, g, f0["u"], f0["u_gas"])
    terms1 = binding(y, h, f1["u"], f1["u_gas"])
    split = {k: m*(terms1[k]-terms0[k]) for k in LABELS}
    change = m*(f1["u"]-f0["u"])
    v.near(math.fsum(split.values()), change, "binding changes", TOL)
    terms = ("pm_energy", "diagonal", "short_gas", "short_cross", "short_points")
    updates = {"minus_diagonal" if k == "diagonal" else k:
               (-m if k == "diagonal" else m)*(f1[k]-f0[k]) for k in terms}
    v.near(math.fsum(updates.values()), change, "solver binding terms", TOL)
    point, point_l1 = path(x["dm"], y["dm"], g["dm"], h["dm"], a, b, v.XYZ)
    args = (x["gas"], y["gas"], g["gas"], h["gas"], a, b)
    face = step["face_work"]
    check = v.near(transported(*args), face, "transport work", TOL)
    wg, wd = step["gas_work"], step["dm_work"]
    expansion, curvature = kick_terms(x["dm"], g["dm"], h["dm"], a, b, step)
    v.near(expansion+curvature, wd-point, "point path identity", TOL)
    mechanical = math.fsum((right["eg"]-left["eg"], right["kd"]-left["kd"], -wg, -wd))
    out = dict(defect=step["defect"], gas_work=wg, dm_work=wd, face=face,
               face_identity_error=check, gas_minus_face=wg-face,
               dm_line=point, dm_line_l1=point_l1, binding_change=change,
               dm_factor=expansion, dm_curvature=curvature, **updates,
               **{"binding_"+k: value for k, value in split.items()})
    for key, coord in zip(PATHS, (CENTRE, v.XYZ)):
        line, l1 = path(*args, coord)
        pieces = parts(wg, wd, face, line, point, mechanical, change, step["defect"])
        out.update({key+"_"+k: value for k, value in pieces.items()})
        out[key+"_line"] = line
        out[key+"_line_l1"] = l1
    v.require(all(map(math.isfinite, out.values())), "nonfinite step work")
    return out


def reduce_case(case, raw):
    summary, inventory = v.read(raw, case)
    steps = [interval(s, x, y) for s, x, y in matched(summary["steps"], inventory[:-1], inventory[1:])]
    signed = {k: math.fsum(r[k] for r in steps) for k in steps[0]}
    absolute = {k: math.fsum(abs(r[k]) for r in steps) for k in steps[0]}
    v.near(signed["defect"], summary["totals"]["defect"], "cumulative defect", TOL)
    for key in PATHS:
        terms = ("mechanical", "gas_path", "dm_path", "binding_path")
        v.near(math.fsum(signed[key+"_"+k] for k in terms), signed["defect"], "total split", TOL)
    return dict(steps=steps, signed=signed, sum_absolute=absolute)


def review(directory):
    body = (directory/"provenance.json").read_bytes()
    meta = json.loads(body, object_pairs_hook=v.unique)
    base = v.review(directory, "expanding")
    v.require(base["passed"], "missing prerequisite")
    cases = {}
    for case in v.cases("expanding"):
        name = v.name(case)
        data = v.receipt(directory, case, meta["runs"][name], base["binary"])
        cases[name] = reduce_case(case, data)
    return dict(manifest=sha256(body).hexdigest(), revision=base["revision"], cases=cases,
                arithmetic_passed=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.rows), indent=2, sort_keys=True, allow_nan=False))
