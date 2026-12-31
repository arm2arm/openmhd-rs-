"""Decompose the measured kinematic work on tensor-product Voronoi cells."""

import json
from math import cos, fsum, hypot, pi, sin, tau
from pathlib import Path
import sys

from long_work import Operator, bodies, displacement, near, parse, read, require


def planes(w):
    face = [.5*(x+y) for x,y in zip(w, w[1:]+w[:1])]
    return [(.5*(face[i-1]+r), r-face[i-1]) for i,r in enumerate(face)]


def amplitude(u):
    phases = [tau*i/len(u) for i in range(len(u))]
    return hypot(*(fsum(x*fn(p) for x,p in zip(u, phases)) for fn in (sin, cos)))


def analyze(raw, old, baseline, n, d):
    header, ends, _, scale, step, _ = read(raw, n, d, old)
    require(header == baseline["header"], "state")
    drift = step["drift"]
    # At the opening kick the nine cells in each plane have area 1/9.
    rows = [r for label,r in parse(raw) if label == "GAS"][:9*n]
    w = []
    for i in range(n):
        plane = rows[i::n]
        w.append(fsum(r["width"]*(r["vx"]+step["k0"]*r["gx"]) for r in plane)
                 /fsum(r["width"] for r in plane))
    c,s = map(list, zip(*planes(w)))
    for point in ends[0]["dm"]:
        speed = 2*point["mid"]-point["vx"]
        w.append(speed)
        c.append(speed)
        s.append(0.)
    states = [bodies(e["gas"],e["dm"]) for e in ends]
    delta = [displacement(a,b) for a,b in zip(*states)]
    dx = max(abs(v.x-drift*u) for v,u in zip(delta,c))
    dw = max(abs(v.width-drift*u) for v,u in zip(delta,s))
    near(dx, 0., "displacement")
    near(dw, 0., "width")
    ratio = amplitude([v.x/drift for v in delta[:n]])/amplitude(w[:n])
    expected = cos(pi/n)**2
    near(ratio, expected, "centroid response", 1e-10)
    j = scale*drift/2
    op = Operator(n)
    terms = {"lg": [], "lx": []}
    for state,e in zip(states, ends):
        for key,f in op.solve(state).items():
            for a,r,v,u,g in zip(state, e["gas"]+e["dm"], w,c,f):
                q = r["mid"]
                h = a.mass*g.binding
                terms[key].append((h*(e["k"]-j)*q, h*j*(q-v), h*j*(v-u)))
    result = {}
    for key,group in terms.items():
        total = baseline["totals"][key]["terms"]["kinematics"]
        clock, fluid, plane = map(fsum,zip(*group))
        residual = clock+fluid+plane-total
        near(residual, 0., "kinematics")
        result[key] = dict(clock=clock, fluid=fluid, plane=plane, closure=residual)
    return dict(observed=ratio, expected=expected, max_dx=dx, max_dw=dw, terms=result)


if __name__ == "__main__":
    n,d = map(int,sys.argv[1:])
    old = Path("previous.txt").read_text() if d == 3 else None
    data = analyze(Path("trace.txt").read_text(), old,
                   json.loads(Path("baseline.txt").read_bytes()), n, d)
    print(json.dumps(data, sort_keys=True, indent=2, allow_nan=False))
