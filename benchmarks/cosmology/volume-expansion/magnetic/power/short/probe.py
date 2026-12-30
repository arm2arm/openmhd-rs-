"""Read-only short interaction audit at the recorded kick boundaries."""

import json
import math
from math import fsum
from pathlib import Path
import sys

from slab import Project

if (Path(__file__).resolve().parents[1] / "power.py").is_file():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from power import MG, MD, account, near, parse, require, take


def fixed(d):
    return [dict(mass=MD/d, x=(j/d-.06*math.sin(math.tau*j/d-1)/math.tau) % 1, mid=0.)
            for j in range(d)]


def planes(rows, n, k, is_gas):
    require([r["id"] for r in rows] == list(range(9*n)), "ordering")
    result = []
    peak = 0.
    for i in range(n):
        plane = rows[i::n]
        total = fsum(r["mass"] for r in plane)
        require(total > 0, "plane mass")
        width = fsum(r["width"] for r in plane)/9 if is_gas else None
        values = {}
        for key in ("x", "vx", "sx", "fine", "lx3", "lx15"):
            if key in rows[0]:
                values[key] = fsum(r[key]*r["mass"] for r in plane)/total
        values["mid"] = fsum((r["vx"]+.5*k*r["gx"])*r["mass"] for r in plane)/total
        for r in plane:
            spread = [r["x"]-values["x"], r["vx"]+.5*k*r["gx"]-values["mid"],
                      r["vy"]+.5*k*r["gy"], r["vz"]+.5*k*r["gz"]]
            if is_gas:
                require(r["width"] > 0., "width")
                spread.extend([r["width"]-width, 9*r["mass"]/r["width"]-total/width])
            peak = max(peak, *map(abs, spread))
        result.append(dict(values, mass=total, width=width))
    require(peak <= 1e-10, "broken planar symmetry")
    if is_gas:
        near(fsum(g["width"] for g in result), 1., "periodic gas cover", 1e-11)
        for g, h in zip(result, result[1:]+result[:1]):
            gap = h["x"]-g["x"]-.5*(g["width"]+h["width"])
            near(gap-round(gap), 0., "slab gap", 1e-11)
    near(fsum(g["mass"] for g in result), MG if is_gas else MD, "inventory")
    return result, peak


def read(raw, n, d, previous):
    rows = parse(raw)
    header = take(rows, "PROBE")
    require((header["n"],header["d"]) == (n,d), "wrong case")
    start = take(rows, "STATE")
    kicks, ends = [], []
    for _ in range(2):
        cost = take(rows, "COST")
        work = sum(cost[k] for k in ("field", "search", "replay", "extra", "reserve"))
        require(0 < cost["nodes"] <= 1e6 and 0 < work <= 5e8 and cost["reserve"] == 2e6,
                "budget")
        fixed_u = {}
        for q in (3,15):
            f = take(rows, "FIX")
            require(f["d"] == q, "fixed load")
            fixed_u[q] = f["u"]
        fine = take(rows,"FINE")["u"] if cost["extra"] else None
        gas = [take(rows,"GAS") for _ in range(9*n)]
        dm = [take(rows,"DM") for _ in range(9*d)]
        ends.append(dict(gas=gas, dm=dm, cost=cost, fixed=fixed_u, fine=fine))
        k = [take(rows, "PART") for _ in range(6)]
        require([p["key"] for p in k] == ["lg","lx","ld","sg","sd","sx"], "keys")
        kicks.append(k)
    step = take(rows, "STEP")
    stop = take(rows, "STATE")
    resource = take(rows, "END")
    require(next(rows,None) is None and start["i"] == 0 and stop["i"] == step["i"] == 1,
            "interval")
    require(stop["deformation"] > 1e-10 and step["transported"] > 1e-10, "motion")
    parts = account(start, stop, step, *kicks)
    if d == 3:
        old = parse(previous)
        take(old, "CASE")
        for r, label in [(start,"STATE"), *((p,"PART") for batch in kicks for p in batch),
                         (step,"STEP"), (stop,"STATE")]:
            baseline = take(old, label)
            require(r.keys() == baseline.keys(), "schema")
            for key, x in r.items():
                if key == "key":
                    require(x == baseline[key], "key")
                else:
                    near(x, baseline[key], "archived "+key)
    for i,e in enumerate(ends):
        e["k"] = step["k"+str(i)]
        e["gas"], pg = planes(e["gas"],n,e["k"],True)
        e["dm"], pd = planes(e["dm"],d,e["k"],False)
        e["spread"] = max(pg,pd)
        e["sx"] = kicks[i][-1]["u"]
    for p,q in zip(ends[0]["dm"], fixed(d)):
        near(p["x"], q["x"], "seed")
        near(p["mass"], q["mass"], "point mass")
    return header, ends, parts, (start["a"]+stop["a"])/2, step, resource


def work(body, field, key="mid"):
    return fsum(x["mass"]*x[key]*g for x,g in zip(body,field))


def live(ends, scale, label=None, rule=None):
    if rule:
        fields = [rule.field(e["gas"],e["dm"]) for e in ends]
    else:
        fields = [dict(u=e[label], **{s:[x[label] for x in e[s]] for s in ("gas","dm")})
                  for e in ends]
    gas, dm = [fsum(e["k"]*work(e[s],f[s]) for e,f in zip(ends,fields))
               for s in ("gas","dm")]
    binding = scale*(fields[1]["u"]-fields[0]["u"])
    return fields, dict(gas=gas, dm=dm, binding=binding, defect=gas+dm+binding)


def compare(left, right):
    a, work0 = left
    b, work1 = right
    return dict(max_du=max(abs(x["u"]-y["u"]) for x,y in zip(a,b)),
                max_dg=max(abs(u-v) for x,y in zip(a,b) for s in ("gas","dm")
                           for u,v in zip(x[s],y[s])),
                delta_R=work0["defect"]-work1["defect"])


def frozen(ends, scale, d, rule):
    points = fixed(d)
    f = [rule.field(e["gas"], points) for e in ends]
    long = [[x["lx"+str(d)] for x in e["gas"]] for e in ends]
    def residual(acc, energy):
        kick = fsum(e["k"]*work(e["gas"],g) for e,g in zip(ends,acc))
        binding = scale*(energy[1]-energy[0])
        return dict(kick=kick, binding=binding, defect=kick+binding,
                    initial_power=work(ends[0]["gas"], acc[0], "vx"))
    lx = residual(long,[e["fixed"][d] for e in ends])
    sx = residual([x["gas"] for x in f],[x["u"] for x in f])
    return dict(lx=lx,sx=sx,total=lx["defect"]+sx["defect"],
                initial_power=lx["initial_power"]+sx["initial_power"])


def reduce(raw, n, d, previous=None):
    header, ends, parts, scale, step, resource = read(raw,n,d,previous)
    native = live(ends,scale,"sx")
    for key, value in native[1].items():
        near(value,parts["sx"][key],"native plane "+key)
    rules = [Project(p) for p in (1,2,4)]
    projections = [live(ends,scale,rule=r) for r in rules]
    changes = [compare(a,b) for a,b in zip(projections,projections[1:])]
    require(changes[-1]["max_du"] <= 1e-14 and changes[-1]["max_dg"] <= 1e-11
            and abs(changes[-1]["delta_R"]) <= 1e-14, "unstable reference")
    rule = rules[-1]
    ref = projections[-1]
    fine = None
    if all(e["fine"] is not None for e in ends):
        fine = compare(live(ends,scale,"fine"),ref)
    split = rule.changes(ends[0]["gas"],ends[1]["gas"],ends[0]["dm"],ends[1]["dm"])
    split = {k:v*scale for k,v in split.items()}
    near(fsum(split.values()),ref[1]["binding"],"decomposition")
    split["translation_plus_kicks"] = split["translation"]+ref[1]["gas"]+ref[1]["dm"]
    fixed_rows = {str(q):frozen(ends,scale,q,rule) for q in (3,15)}
    nodes = sum(r.nodes for r in rules)
    require(nodes <= 2e6, "combined audit budget")
    return dict(header=header, parts=parts, defect=step["defect"], reference=ref[1],
                live_cross=parts["lx"]["defect"]+parts["sx"]["defect"],
                changes=changes, base_error=compare(native,ref), fine_error=fine,
                split=split, fixed=fixed_rows, spread=max(e["spread"] for e in ends),
                costs=[e["cost"] for e in ends], slab_nodes=nodes, resources=resource)


if __name__ == "__main__":
    n,d = map(int,sys.argv[1:])
    previous = Path(f"tree-guide-{n}-4.txt").read_text() if d == 3 else None
    report = reduce(Path("trace.txt").read_text(),n,d,previous)
    print(json.dumps(report,indent=2,sort_keys=True,allow_nan=False))
