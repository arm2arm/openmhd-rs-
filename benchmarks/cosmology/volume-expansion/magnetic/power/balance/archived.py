"""Read-only volume accounting on earlier first-interval REANA traces."""

import json
from math import fsum
from pathlib import Path

from balance import Layers, Operator, chord, predict, speeds
from long_work import bodies, displacement
from planar import energy
from power import near, parse, require
from probe import read
from verify import source

PARENT = Path(__file__).resolve().parents[1]


def first(n,d):
    tag = f"n{n}d{d}"
    folder = PARENT/"short"/("sparse" if d == 3 else "dense")
    raw = source(folder,tag).decode()
    old = source(PARENT/"rows",f"tree-guide-{n}-4").decode() if d == 3 else None
    header, ends, native, scale, step, _ = read(raw,n,d,old)
    long = json.loads(source(PARENT/"long/rows", tag))
    require(header == long["header"], "state")
    gas = [r for k,r in parse(raw) if k == "GAS"][:9*n]
    states = [bodies(e["gas"],e["dm"]) for e in ends]
    delta = [displacement(a,b) for a,b in zip(*states)]
    w,c,geometry = speeds(n,dict(gas=gas,k=step["k0"],drift_speed=[
        2*x["mid"]-x["vx"] for x in ends[0]["dm"]]),delta,step["drift"])
    op = Operator(n)
    low, high = Layers(2), Layers(4)
    # No face list in these earlier traces. Only the volume derivative
    # returned by slope enters M. Discard the empty face sum entirely.
    coarse, fine = [chord(n,states[0],delta,[],op,p,order)
                    for p,order in ((low,4),(high,8))]
    endpoints = [{**op.solve(s), **high.solve(s,n)} for s in states]
    require(low.nodes+high.nodes <= 4e6, "projection budget")
    components = {}
    j = scale*step["drift"]/2
    for key,g in fine.items():
        refinement = max(abs(g[k]-coarse[key][k]) for k in ("mass","width","gas","dm"))
        near(refinement,0., "refinement")
        terms = dict(mass=scale*g["mass"], width=scale*g["width"], centroid=0.,
                     gather=0., gradient=scale*(g["gas"]+g["dm"]), clock=0., fluid=0.)
        u,work = [],[]
        for e,state,sol in zip(ends,states,endpoints):
            field = sol[key]
            u.append(energy(state,field))
            for z,b,f,v,h,r in zip(e["gas"]+e["dm"],state,field,w,c,delta):
                p = z["mid"]
                k = e["k"]
                force = b.mass*f.binding
                terms["centroid"] += j*force*(v-h)
                terms["fluid"] += j*force*(p-v)
                terms["clock"] += (k-j)*force*p
                terms["gradient"] += .5*scale*r.x*force
                terms["gather"] += k*p*b.mass*(f.spectral-f.binding)
                work.append(k*p*b.mass*f.spectral)
        near(fsum(g[k] for k in ("gas","dm","mass","width")),u[1]-u[0],"integrated binding")
        terms["refinement"] = refinement
        terms["kick_error"] = fsum(work)-native[key]["gas"]-native[key]["dm"]
        terms["binding_error"] = scale*(u[1]-u[0])-native[key]["binding"]
        if key in long["totals"]:
            near(terms["mass"],long["totals"][key]["terms"]["mass"],"long mass")
        components[key] = terms
    total = {k:fsum(g[k] for g in components.values()) for k in
             ("centroid","mass","width","gather","clock","fluid","gradient")}
    points = native["ld"]["defect"]+native["sd"]["defect"]
    return dict(predict(total,points,step["defect"]), components=components,
                geometry=geometry, nodes=low.nodes+high.nodes, solves=op.calls)


if __name__ == "__main__":
    rows = {}
    for n in (3,6):
        for d in (3,15):
            try:
                rows[f"n{n}d{d}"] = first(n,d)
            except ValueError as exc:
                if "budget" not in str(exc):
                    raise
                rows[f"n{n}d{d}"] = dict(failure=str(exc))
    print(json.dumps(rows, sort_keys=True, indent=2, allow_nan=False))
