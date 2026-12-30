"""Predict full moving-volume work from signed transfers and both kick states."""

import json
from math import fsum
from pathlib import Path
import sys

from layers import Layers
from centroids import planes as motion
from long_work import bodies
from planar import ORDER, Operator, cuts, displacement, energy, move, slope
from power import history, near, parse, require, take
from probe import planes


def face_changes(n, faces, left, right, transported):
    require(len(faces) == 27*n, "face inventory")
    change = [[] for _ in left]
    pairs = set()
    for i,j,f in faces:
        require(0 <= i < j < len(left) and (i,j) not in pairs, "face IDs")
        pairs.add((i,j))
        change[i].append(-f)
        change[j].append(f)
    near(fsum(abs(f) for _,_,f in faces), transported, "absolute transport")
    for a,b,values in zip(left, right, change):
        require(len(values) == 6, "incidence count")
        near(b["mass"]-a["mass"], fsum(values), "signed incidence")


def endpoint(rows, n):
    cost = take(rows, "COST")
    charge = fsum(cost[k] for k in ("field","search","replay","extra","reserve"))
    require(0 < cost["nodes"] <= 1e6 and 0 < charge <= 5e8 and cost["reserve"] == 2e6,
            "work budget")
    for q in (3,15):
        require(take(rows, "FIX")["d"] == q, "fixed load")
    if cost["extra"]:
        take(rows, "FINE")
    gas = [take(rows,"GAS") for _ in range(9*n)]
    dm = [take(rows,"DM") for _ in range(27)]
    kicks = [take(rows,"PART") for _ in range(6)]
    return dict(charge=charge, gas=gas, dm=dm, native={p["key"]:p for p in kicks})


def prepare(e, n, k):
    gas, a = planes(e["gas"], n, k, True)
    dm, b = planes(e["dm"], 3, k, False)
    e.update(state=bodies(gas, dm), k=k, q=[r["mid"] for r in gas+dm], spread=max(a,b),
             drift_speed=[2*r["mid"]-r["vx"] for r in dm])


def speeds(n, e, delta, drift):
    w = []
    for i in range(n):
        plane = e["gas"][i::n]
        w.append(fsum(r["width"]*(r["vx"]+e["k"]*r["gx"]) for r in plane)
                 /fsum(r["width"] for r in plane))
    c,s = map(list, zip(*motion(w)))
    c.extend(e["drift_speed"])
    w.extend(e["drift_speed"])
    dx = max(abs(v.x-drift*u) for u,v in zip(c,delta))
    dw = max(abs(v.width-drift*u) for u,v in zip(s,delta))
    near(dx, 0., "centroids")
    near(dw, 0., "width")
    return w, c, max(dx,dw)


def face_mass(n, faces, field):
    return fsum(f*(field[j % n].phi-field[i % n].phi) for i,j,f in faces)


def chord(n, state, delta, faces, op, short, order):
    """Integrate across each PM interval. Short forces need no PM splits."""
    total = {}
    for long,knots in ((True, cuts(state,delta)), (False,[0.,1.])):
        for a,b in zip(knots,knots[1:]):
            h = (b-a)/2
            for x,weight in ORDER[order]:
                for t in (a+h*(1-x), a+h*(1+x)):
                    z = move(state,delta,t)
                    fields = op.solve(z) if long else short.solve(z,n)
                    for key,f in fields.items():
                        g = slope(n,z,f,delta)
                        g["face"] = face_mass(n,faces,f)
                        total.setdefault(key,[]).append((weight*h,g))
    return {key:{k:fsum(w*r[k] for w,r in group) for k in group[0][1]}
            for key,group in total.items()}


def component(key, ends, scale, drift, w, c, delta, fine, coarse):
    """All predictions are formed from the physical fields and transfers."""
    refinement = max(abs(value-coarse[k]) for k,value in fine.items())
    near(refinement, 0., "chord refinement")
    near(fine["mass"], fine["face"], "mass versus signed transfers")
    j = scale*drift/2
    terms = dict(mass=scale*fine["face"], width=scale*fine["width"],
                 gradient=scale*(fine["gas"]+fine["dm"]),
                 centroid=0., clock=0., fluid=0., gather=0.)
    discrepancies = []
    values = []
    for e in ends:
        f = e["fields"][key]
        values.append(energy(e["state"], f))
        native = e["native"][key]
        work = {"gas":0., "dm":0.}
        for b,s,q,v,u,r in zip(e["state"], f, e["q"], w, c, delta):
            k = e["k"]
            h = b.mass*s.binding
            terms["centroid"] += j*h*(v-u)
            terms["clock"] += (k-j)*h*q
            terms["fluid"] += j*h*(q-v)
            terms["gather"] += k*b.mass*q*(s.spectral-s.binding)
            terms["gradient"] += .5*scale*h*r.x
            work["gas" if b.width else "dm"] += k*b.mass*q*s.spectral
        discrepancies.append(dict(u=values[-1]-native["u"],
                                  gas=work["gas"]-native["gas"], dm=work["dm"]-native["dm"]))
    change = values[1]-values[0]
    near(fsum(fine[k] for k in ("mass","width","gas","dm")), change, "integrated binding")
    return dict(terms=terms, comparison=discrepancies, refinement=refinement,
                volume_minus_face=scale*(fine["mass"]-fine["face"]))


def predict(terms, points, observed):
    cm = terms["centroid"]+terms["mass"]
    predictions = dict(C=terms["centroid"], CM=cm, CMS=cm+terms["width"],
                       full=fsum(terms.values())+points)
    residual = {k:observed-p for k,p in predictions.items()}
    return dict(terms=terms, point_pairs=points, observed=observed,
                predictions=predictions, residual=residual,
                passes={k:abs(v) <= 1e-14 for k,v in residual.items()},
                mass_improves=abs(residual["CM"]) < abs(residual["C"]),
                width_improves=abs(residual["CMS"]) < abs(residual["CM"]))


def interval(n, ends, faces, scale, step):
    face_changes(n,faces,ends[0]["gas"],ends[1]["gas"],step["transported"])
    op = Operator(n)
    low, high = Layers(2), Layers(4)
    for i,e in enumerate(ends):
        prepare(e,n,step["k"+str(i)])
        e["fields"] = {**op.solve(e["state"]), **high.solve(e["state"], n)}
    start = ends[0]["state"]
    delta = [displacement(a,b) for a,b in zip(start, ends[1]["state"])]
    require(all(v.mass == 0 for v in delta[n:]), "particle inventory")
    w,c,error = speeds(n,ends[0],delta,step["drift"])
    coarse = chord(n,start,delta,faces,op,low,4)
    fine = chord(n,start,delta,faces,op,high,8)
    require(low.nodes+high.nodes <= 4e6, "combined projection budget")
    by_key = {k:component(k,ends,scale,step["drift"],w,c,delta,fine[k],coarse[k])
              for k in fine}
    terms = {label:fsum(t["terms"][label] for t in by_key.values())
             for label in by_key["lg"]["terms"]}
    points = 0.
    for key in ("ld","sd"):
        a,b = [e["native"][key] for e in ends]
        points += a["dm"]+b["dm"]+scale*(b["u"]-a["u"])
    return dict(predict(terms,points,step["defect"]), components=by_key,
                geometry_error=error, charge=max(e["charge"] for e in ends),
                spread=max(e["spread"] for e in ends), short_nodes=low.nodes+high.nodes,
                long_calls=op.calls, transported=step["transported"])


def reduce_case(raw, previous, seed, n, steps):
    native = "\n".join(line for line in raw.splitlines() if line.split()[0] in
                       ("CASE","STATE","PART","STEP","CELL","RESTART","END"))+"\n"
    require(native.split(" rss=")[0] == previous.split(" rss=")[0], "archived physical rows")
    prior,_ = history(native,"tree",seed,n,steps)
    rows = parse(raw)
    take(rows,"CASE")
    start = take(rows,"STATE")
    results = []
    for i in range(1,steps+1):
        ends = [endpoint(rows,n) for _ in range(2)]
        packet = [take(rows,"FACE") for _ in range(27*n)]
        faces = [(int(r["lo"]),int(r["hi"]),r["mass"]) for r in packet]
        step = take(rows,"STEP")
        if i == steps:
            for _ in range(9*n):
                take(rows,"CELL")
        stop = take(rows,"STATE")
        results.append(interval(n,ends,faces,(start["a"]+stop["a"])/2,step))
        start = stop
    if steps == 4:
        take(rows,"RESTART")
    take(rows,"END")
    require(next(rows,None) is None, "trailing output")
    terms = {k:fsum(r["terms"][k] for r in results) for k in results[0]["terms"]}
    errors = {key:max(abs(p[k]) for r in results for p in r["components"][key]["comparison"]
                      for k in p) for key in results[0]["components"]}
    points = fsum(r["point_pairs"] for r in results)
    near(points, prior["point_only"], "point work")
    total = predict(terms,points,prior["defect"])
    return dict(total=total, peak_native_error=errors,
                reconstruction_ok=max(errors.values()) <= 1e-14 and total["passes"]["full"]
                and all(r["passes"]["full"] for r in results), intervals=results)


if __name__ == "__main__":
    seed,n,count = sys.argv[1:]
    result = reduce_case(Path("trace.txt").read_text(),Path("original.txt").read_text(),
                         seed,int(n),int(count))
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
