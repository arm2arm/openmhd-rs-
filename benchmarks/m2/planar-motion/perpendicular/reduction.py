"""Reconstruct the perpendicular Riemann solution and compare exact cell averages."""
import argparse
import csv
from decimal import Decimal as D, localcontext
from math import fsum, isfinite
from pathlib import Path

from campaign import BRANCHES, SHOCK, SIZES, receipts, require

TOL = 1e-10
B = D("0.8")
P = D("0.6")
TIME = 3/32
FIELDS = ("x", "center", "width", "rho", "p", "ux", "uy", "uz", "bx", "by", "bz", "energy")
AUDIT = ("time", "rho_min", "p_min", "gcl", "solve", "volume", "faces", "uniform",
         "symmetry", "field", "peak", "mass", "px", "py", "pz", "energy", "fit", "face", "limited")


def jump():
    # Independent reference, working in compression rather than front speed.
    # Solve s(E2-E1) = u(E1+p1+B1²/2) in the laboratory frame.
    with localcontext() as ctx:
        ctx.prec = 48
        low, high = D("1.1"), D("3.9")
        e1 = 3*P/2 + (1+B*B)/2
        for _ in range(160):
            r = (low+high)/2
            s = 1/(r-1)
            b = r*B
            p = P+r/(r-1)+(B*B-b*b)/2
            e2 = (3*p+b*b)/2
            if s*(e2-e1) > e1+P+B*B/2:
                low = r
            else:
                high = r
        require(r > 1 and p**3 > P**3*r**5 and s > 0, "compressive branch")
        require((1+s)**2 > 1+B*B and s*s*r < 5*p/3+b*b, "fast speeds")
        def flux(rho, v, pressure, field):
            return (rho*v, rho*v**2+pressure+field**2/2,
                    v*(rho*v**2/2+5*pressure/2+field**2), v*field)
        pairs = zip(flux(1, 1+s, P, B), flux(r, s, p, b))
        require(max(abs(x-y) for x,y in pairs) < D("1e-40"), "reference conservation")
        return s, r, p, b


def check_jump(body):
    target = jump()
    line = body.split(" ... JUMP ", 1)[1].splitlines()[0]
    values = tuple(map(D, line.split()))
    require(len(values) == 4 and max(abs(x-y) for x,y in zip(values, target)) < D("1e-12"),
            "solver-independent jump check")
    text = (SHOCK / "rows/jump.txt").read_text()
    old = tuple(map(D, text.split(" ... JUMP ", 1)[1].splitlines()[0].split()))
    s, r, p, _ = target
    require(len(old) == 3 and max(abs(x-y) for x,y in zip(old, (r,p,s))) < D("1e-12"),
            "carried-field jump differs")
    return target


def record(fields, tokens):
    require(len(fields) == len(tokens), "truncated diagnostic")
    vals = list(map(float, tokens))
    require(all(map(isfinite, vals)), "nonfinite state")
    return dict(zip(fields, vals))


def close(x, y, label):
    require(abs(x-y) <= TOL, label)


def decode(body, kind, mode, n):
    lines = iter(body.split(" ... ", 1)[1].splitlines())
    steps = 8*n if kind == "shock" else 4
    dt = TIME/(8*n)
    header = next(lines).split()
    require(header[:5] == ["START", kind.title(), mode.title(), str(n), str(steps)]
            and float(header[5]) == dt, "different initial setup")
    frames, audits = {}, []
    for step in range(steps+1):
        save = kind != "shock" or step % n == 0
        if save:
            cells = []
            for index in range(n):
                row = next(lines).split()
                require(row[:3] == ["CELL", str(step), str(index)], "sampling order")
                c = record(FIELDS, row[3:])
                require(min(c["width"], c["rho"], c["p"]) > 0, "positive saved interval")
                kinetic = c["rho"]*fsum(c["u"+j]**2 for j in "xyz")/2
                magnetic = fsum(c["b"+j]**2 for j in "xyz")/2
                close(c["energy"], 1.5*c["p"]+kinetic+magnetic, "total energy")
                if step == 0:
                    close(c["center"], (index+.5)/n, "initial geometry")
                    close(c["width"], 1/n, "initial width")
                    close(c["x"], (index+.5+(.08 if index%2 == 0 else -.08))/n, "offset")
                    close(c["ux"], .25 if kind == "uniform" else (1 if index < n/2 else -1),
                          "velocity")
                    close(c["rho"], 1., "upstream density")
                    close(c["p"], .6, "upstream pressure")
                    close(c["bz"], .8, "upstream field")
                elif mode == "fixed":
                    for k in ("x", "center", "width"):
                        close(c[k], frames[0][index][k], "fixed geometry")
                cells.append(c)
            for i, c in enumerate(cells):
                prev = cells[i-1]
                close(c["center"]-.5*c["width"], prev["center"]+.5*prev["width"]-(i == 0),
                      "periodic face")
                close(c["center"]-.5*c["width"], .5*(c["x"]+prev["x"]-(i == 0)), "bisector")
            frames[step] = cells
        row = next(lines).split()
        require(row[:2] == ["AUDIT", str(step)], "step order")
        entry = record(AUDIT, row[2:])
        require(entry["time"] == step*dt and min(entry["rho_min"],entry["p_min"]) > 0,
                "time or positivity")
        for key in AUDIT[3:]:
            if key != "peak":
                require(abs(entry[key]) <= (1e-9 if key == "solve" else TOL), key)
        if step == 4 and kind != "uniform":
            require(entry["peak"] > .8+1e-5, "magnetic amplification")
        if save:
            close(entry["peak"], max(c["bz"] for c in cells), "magnetic peak")
            for key, initial in (("rho", 1.), ("bz", .8), ("energy", frames[0][0]["energy"])):
                close(fsum(c[key]*c["width"] for c in cells), initial, key+" budget")
            close(fsum(c["rho"]*c["ux"]*c["width"] for c in cells),
                  .25 if kind == "uniform" else 0., "axial momentum")
        if kind == "probe" and step > 0:
            require(next(lines) == f"RESTART {step}", "missing exact continuation")
        audits.append(dict(step=step, **entry))
    require(next(lines) == "ok", "extra records")
    if mode == "moving":
        require(any(abs(c["x"]-a["x"]) > 1e-6 for a,c in zip(frames[0], frames[steps])),
                "inactive moving control")
    return frames, audits


def controls(packets):
    ok, raw = packets["jump"]
    require(ok, "jump control failed")
    check_jump(raw)
    eligible = []
    for mode in BRANCHES:
        passed = True
        for trial in ("uniform", "probe"):
            tag = f"{mode}-{trial}"
            ok, raw = packets[tag]
            if ok:
                decode(raw, trial, mode, 16)
            else:
                passed = False
        if passed:
            eligible.append(mode)
    return eligible


def reference(c, t, star):
    """Exact averages of conserved state and Bz, followed by pressure recovery."""
    with localcontext() as ctx:
        ctx.prec = 48
        width = D.from_float(c["width"])
        center = D.from_float(c["center"])-D("0.5")
        a, b = center-width/2, center+width/2
        half = D(3)/16
        weight = min(b,half)-max(a,-half)
        if weight <= 0:
            return 0., {}
        elapsed = D.from_float(t)
        reach = (1+(1+B*B).sqrt())*elapsed
        require(max(abs(a),abs(b))+reach < D("0.5"), "window may sample the seam rarefaction")
        s, r, p, field = star
        front = s*elapsed
        left = max(D(0), min(-front,b)-a)/width
        right = max(D(0), b-max(a,front))/width
        middle = 1-left-right
        require(middle >= -D("1e-40"), "cut order")
        incident = left+right
        rho = r*middle+incident
        u = (left-right)/rho
        bz = field*middle+B*incident
        energy = ((3*p+field**2)*middle+(1+3*P+B**2)*incident)/2
        gas = (2*energy-rho*u*u-bz*bz)/3
        target = dict(rho=rho, p=gas, ux=u, bz=bz, energy=energy,
                      total=gas+bz*bz/2, flux=D(1))
        return float(weight), {k:float(v) for k,v in target.items()}


def profile(cells, t, star, key, data):
    faces = []
    observed = []
    for i, c in enumerate(cells):
        w, exact = reference(c, t, star)
        total = c["p"]+fsum(c["b"+j]**2 for j in "xyz")/2
        value = dict(c, total=total, flux=c["bz"]/(.8*c["rho"]))
        data["cells"].append(dict(key, i=i, weight=w, **value,
                                  **{"exact_"+k:exact.get(k) for k in METRICS}))
        if w > 0.:
            observed.append((w,value,exact))
        if i > 0:
            pos = c["center"]-.5*c["width"]-.5
            if TOL < abs(pos) <= 3/16+TOL:
                faces.append((pos, (previous-total)*(1. if pos>0. else -1.)))
        previous = total
    volume = fsum(w for w,_,_ in observed)
    close(volume, 3/8, "window length")
    errors = {}
    for q in METRICS:
        scale = volume if q in ("ux","flux") else fsum(w*abs(a[q]) for w,_,a in observed)
        diff = [w*(v[q]-a[q]) for w,v,a in observed]
        errors[q+"_l1"] = fsum(map(abs,diff))/scale
        errors[q+"_bias"] = fsum(diff)/scale
    fronts = {}
    if t:
        for side, sign in (("left",-1),("right",1)):
            at, drop = max((x for x in faces if sign*x[0] > 0.),key=lambda x:x[1])
            fronts[side] = abs(at)
            fronts[side+"_h"] = (abs(at)-float(star[0])*t)*key["n"]
            fronts[side+"_drop"] = drop
    else:
        for key_name in ("left","right"):
            fronts.update({key_name:None, key_name+"_h":None, key_name+"_drop":None})
    peak = max(c["bz"] for _,c,_ in observed)
    data["snapshots"].append(dict(key, **errors, **fronts, peak=peak))


METRICS = ("rho","p","bz","ux","energy","total","flux")


def compare(data, mode, endpoints):
    rows = [endpoints.get((mode,n)) for n in SIZES]
    complete = all(q is not None for q in rows)
    checks = {"complete":complete}
    if complete:
        for metric in METRICS:
            for norm in ("l1","bias"):
                field = metric+"_"+norm
                for a,b in zip(rows,rows[1:]):
                    before, after = abs(a[field]), abs(b[field])
                    data["changes"].append(dict(mode=mode, start=a["n"], end=b["n"], field=field,
                                                before=before, after=after, change=after-before))
                    if norm == "l1" and metric in ("rho","p","bz"):
                        checks[f"{field}_{b['n']}"] = after < before
                if norm == "l1" and metric in ("rho","p","bz"):
                    checks[f"{field}_finest"] = rows[-1][field] <= .05
        for side in ("left","right"):
            checks[side] = abs(rows[-1][side+"_h"]) <= 1.
        checks["amplification"] = rows[-1]["peak"] > 1.25*.8
    for name,value in checks.items():
        data["decisions"].append(dict(mode=mode, comparison=name, passed=value))
    return all(checks.values())


def reduce():
    controls_raw = receipts("controls")
    eligible = controls(controls_raw)
    star = check_jump(controls_raw["jump"][1])
    print("Shock speed, density, pressure and Bz", *map(float,star))
    print("Eligible", eligible)
    data = {k:[] for k in ("runs","history","cells","snapshots","changes","decisions")}
    endpoints = {}
    raw = dict(controls_raw, **receipts("profiles"))
    for tag,(ok,body) in raw.items():
        if tag == "jump":
            continue
        mode, suffix = tag.split("-")
        kind = "shock" if suffix.isdigit() else suffix
        n = int(suffix) if kind == "shock" else 16
        case = dict(tag=tag, mode=mode, n=n, kind=kind)
        if not ok:
            audits = [line.split()[1] for line in body.splitlines() if line.startswith("AUDIT ")]
            reasons = [line for line in body.splitlines() if line.startswith(("STOP ", "Error: "))]
            data["runs"].append(dict(case, passed=False, last_audit=audits[-1] if audits else None,
                                     error=" ".join(reasons)))
            print("STOP", tag, audits[-1:] or None, reasons)
            continue
        frames, audits = decode(body,kind,mode,n)
        data["runs"].append(dict(case, passed=True, last_audit=audits[-1]["step"], error=""))
        data["history"].extend(dict(case, **a) for a in audits)
        if kind != "shock":
            continue
        for step, cells in frames.items():
            t = audits[step]["time"]
            profile(cells, t, star, dict(case, step=step, time=t), data)
        q = data["snapshots"][-1]
        endpoints[mode,n] = q
        print(tag, "L1", *(f"{q[field+'_l1']:.8f}" for field in METRICS),
              "front errors in h", q["left_h"], q["right_h"], "peak Bz", q["peak"])
    for mode in BRANCHES:
        passed = compare(data, mode, endpoints)
        failed = [q["comparison"] for q in data["decisions"] if q["mode"] == mode and not q["passed"]]
        print(mode, "PASS" if passed else "FAIL", failed)
    history = data["history"]
    if history:
        for key in ("rho_min", "p_min"):
            print("min",key,min(q[key] for q in history))
        for key in AUDIT[3:]:
            print("max",key,max(abs(q[key]) for q in history))
    for row in data["changes"]:
        if row["change"]>0.:
            print("increase", row["mode"], row["field"], row["end"], row["change"])
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    tables = reduce()
    if args.csv:
        args.csv.mkdir(parents=True,exist_ok=True)
        for label, rows in tables.items():
            if rows:
                with (args.csv/(label+".csv")).open("w",newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
                    writer.writeheader()
                    writer.writerows(rows)
