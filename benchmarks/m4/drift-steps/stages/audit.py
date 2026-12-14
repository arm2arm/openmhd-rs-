"""Audit shared stages from native fixed-metric event histories and cell inventories."""
import hashlib
import math
from pathlib import Path
import sys

import numpy as np

from run import METHODS, require, sha

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from compare import measure, values


def receipt(job, record, raw):
    calls = record["calls"]
    require(job == record["parameters"] and sha(raw) == record["trace"] == calls[0]["stdout"]
            and len(raw) == record["size"], "original trajectory")
    mode = job["mode"]
    expected = METHODS[mode]
    for c in calls:
        require(c["elapsed"] > 0 and c["args"][0:2] == METHODS["global"], "profile")
        if "wrong" not in c["args"]:
            require(c["status"] == 0 and 0 < c["solver"] <= c["elapsed"]
                    and c["args"][:len(expected)] == expected, "driver")
    if mode != "restart":
        require(len(calls) == 1 and calls[0]["args"][len(expected)] == "evolve", "one run")
        return
    require(len(calls) == 10 and calls[0]["args"][-2:] == ["16","direct"], "restart inventory")
    for k, (cut, resume) in enumerate(((1,2), (3,7), (8,9)), 1):
        a,b = calls[cut], calls[resume]
        require(a["args"][-2:] == [str(k), f"cut{k}"]
                and b["args"][-3:] == [str(16-k), f"cut{k}", f"resume{k}"]
                and b["checkpoint"] == calls[0]["checkpoint"], "matching restart")
        split = raw.index(f"LOCAL_EVENT {k+1} ".encode())
        require(sha(raw[:split]) == a["stdout"] and sha(raw[split:]) == b["stdout"],
                "bitwise event continuity")
    require(all(c["status"] and c["args"][-3:] == ["14", "cut2", "wrong"]
                for c in calls[4:7]), "mismatched restart")


def endpoint(it, n, events, end, scale):
    cells = n**3
    label = next(it).split()
    require(label[:4] == [b"C03_SNAPSHOT", str(events).encode(), str(cells).encode(),
                          str(3*cells).encode()] and values(label[4:]) == [end], "snapshot")
    q = np.empty((cells, 18))
    identity = hashlib.sha256()
    for i in range(cells):
        owner = f"{303:016x}{i:016x}".encode()
        line = next(it)
        row = line.split()
        require(len(row) == 29 and row[:5] == [b"CELL",owner,b"0",b"0",b"0"]
                and values(row[5:11]) == [(i//a % n+0.5)/n for a in (1,n,n*n)]+[0.]*3, "cell")
        q[i] = values(row[11:])
        identity.update(line+b"\n")
        for _ in range(6):
            poly = next(it)
            require(poly.startswith(b"POLYGON "+owner+b" "), "polygon")
            identity.update(poly+b"\n")
    require(next(it).split() == [b"END_SNAPSHOT",str(events).encode()] and next(it,None) is None,
            "end of snapshot")
    volume, mass, magnetic = q[:,0], q[:,1], q[:,10:13]
    require(np.all(volume == 1/cells) and np.all(q[:,13:15] > 0) and np.all(mass > 0)
            and np.array_equal(mass/volume,q[:,13]), "positive fields and unit volume")
    require(math.hypot(*(math.fsum(volume*c) for c in magnetic.T))/scale <= 1e-10,"mean field")
    bound = np.linalg.norm(magnetic,axis=1)+1e-12*scale
    radius = np.cbrt(3*volume/(4*np.pi))
    div = {k:float(np.sqrt(np.sum(volume*(radius*v/bound)**2)))
           for k,v in zip(("cell_ls","face_mean","face_limited"),q[:,15:].T)}
    report = dict(divergence=div, endpoint=identity.hexdigest(),
                  totals=[math.fsum(col) for col in q[:,1:6].T])
    fields = dict(density=q[:,13:14], pressure=q[:,14:15], velocity=q[:,2:5]/mass[:,None],
                  magnetic=magnetic)
    return report, fields


def global_control(job, raw):
    """Replay the driver's binary64 clock, including a possible final short step."""
    n, count, end, frame = (job[k] for k in ("n","count","end","frame"))
    it = iter(raw.splitlines())
    require(next(it).decode() == "openmhd-c03-projected-initial-cartesian-drift-hlld-evolution-v1 "
            f"periodic-orszag-tang-v1 {n} 4 {frame} {count} -", "global profile")
    tag, *bits = next(it).split()
    model = values(bits)
    cap, cells, scale = end/count, n**3, 1/math.sqrt(4*math.pi)
    shift = [0.]*3 if frame == "fixed" else [.5,-.25,.125]
    require(tag == b"EVOLUTION" and model[:2] == [end, cap] and min(model[-5:]) > 0
            and math.dist(model[2:-5],[5/3,scale]+shift+[0.]*3)<1e-14, "global model")
    baseline = None
    clock = budget = residual = 0.
    density = pressure = math.inf
    steps = 0
    while clock < end:
        steps += 1
        h = min(cap, end-clock)
        require(steps <= count+1 and clock+h > clock, "positive global step")
        for label in (b"predictor", b"corrector"):
            row = next(it).split()
            require(len(row)==23 and row[:3]==[b"STAGE",str(steps).encode(),label]
                    and int(row[5])==3*cells, "global stage inventory")
            t,stop,dt,cfl,res,gcl,sweep,rho,p,*fields = values(row[6:])
            require((t,stop,dt)==(clock,clock+h,h) and cfl>=dt, "global clock and CFL")
            require(max(abs(gcl),abs(sweep)) <= 1e-12 and math.hypot(*fields[5:])/scale <= 1e-10,
                    "fixed metric and mean field")
            if baseline is None:
                baseline = fields[:5]
            budget = max(budget, *(abs(a-b)/s for a,b,s in zip(fields[:5],baseline,model[-5:])))
            density, pressure = min(density,rho),min(pressure,p)
            residual = max(residual,abs(res))
        clock += h
    require(steps>=count and min(density,pressure)>0 and budget<=1e-10 and residual<=1e-9,
            "global positivity, conservation or projection")
    result, state = endpoint(it,n,steps,end,scale)
    result.update(events=steps, worst_budget=budget, min_density=density, min_pressure=pressure,
                  max_projection=residual, scales=model[-5:], riemann_calls=6*cells*steps,
                  projections=2*steps, cell_closes=cells*steps)
    return result, state


def audit(job, raw):
    n, count, end, frame, mode = (job[k] for k in ("n","count","end","frame","mode"))
    if mode == "global":
        return global_control(job,raw)
    if mode == "mid":
        spec = dict(job, mode="cfl", threads=4,
                    fixture="periodic-orszag-tang-v1", motion=frame)
        diag, state = measure(spec,raw)
        require(diag["mixed_intervals"] >= 2 and diag["pending_peak"] > 0, "old mixed clocks")
        diag.pop("intervals")
        return diag, state
    it = iter(raw.splitlines())
    forced = mode in ("restart","split")
    name = "wide-shared-stages" if mode == "wide" else "shared-stages"
    if forced:
        name += "-half-box"
    require(next(it).decode() == f"openmhd-c03-drift-{name}-v1 periodic-orszag-tang-v1 "
            f"{n} 4 {frame} {count} - 0", "local method")
    tag, *bits = next(it).split()
    model = values(bits)
    shift = [0.]*3 if frame == "fixed" else [.5,-.25,.125]
    scale = 1/math.sqrt(4*math.pi)
    cap, cells, faces = end/count, n**3, 3*n**3
    require(tag == b"LOCAL_MODEL" and model[:2] == [end, cap] and min(model[-5:]) > 0
            and math.dist(model[2:-5],[scale]+shift)<1e-14, "model and chart")
    events = raw.count(b"\nLOCAL_EVENT ")
    prev = start = budget = residual = 0.
    pressure = density = math.inf
    intervals = mixed = peak = phase = 0
    totals = [0]*6
    for i in range(1, events+1):
        row = next(it).split()
        require(len(row)==28 and row[0]==b"LOCAL_EVENT" and int(row[1])==i, "event")
        tick, ticks, sync, lo, hi, b2, b3, closed, posts, cross, samples, solves, projections, retries, pending = map(int,row[2:17])
        t,rho,p,injection,res,entropy,*errors = values(row[17:])
        require(prev<t<=end and rho>0 and p>0 and retries==injection==entropy==0,
                "time, positivity, retries or injection")
        require(lo+hi == cells and min(lo,hi)>=0 and b2==b3==0 and ticks>0, "two-bin test")
        if not phase:
            bins = lo,hi
        phase += 1
        require(bins == (lo,hi) and sync == int(tick==ticks), "consistent window")
        if lo and hi:
            require(mode != "equal" and tick*4==phase*ticks and phase<=4, "timing")
            require((closed,samples,solves,projections) ==
                    [(0,faces,faces,2),(hi,0,0,0),(0,faces,faces,1),(cells,0,faces,0)][phase-1],
                    "commits, samples, Riemann solves and projections")
            if phase == 2:
                fine, seam = posts, cross
                require(0<seam<=fine<=faces and 2*fine == 6*hi+seam, "fast-face incidences")
            elif phase == 4:
                require(posts==faces and cross==seam, "synchronized face posts")
            else:
                require(posts==cross==0, "unexpected face transfer")
            require((0<pending<=lo) if phase in (2,3) else pending==0, "passive register")
            if forced:
                require(lo==hi and t==i*cap/4 and (phase!=2 or seam==2*n*n), "forced split")
            mixed += sync
        else:
            require(not forced and phase==1 and sync and
                    (closed,posts,cross,samples,solves,projections,pending)
                    == (cells,faces,0,2*faces,2*faces,2,0), "synchronized Heun control")
        if sync:
            require(0<t-start<=cap+2*math.ulp(end), "macro cap")
            intervals += 1
            start, phase = t, 0
        totals = [a+b for a,b in zip(totals,(closed,posts,cross,samples,solves,projections))]
        prev = t
        density, pressure = min(density,rho),min(pressure,p)
        budget, residual, peak = max(budget,*map(abs,errors)), max(residual,abs(res)), max(peak,pending)
    require(prev==end and not phase and budget<=1e-10 and residual<=1e-9, "terminal time or budget")
    if mode == "equal":
        require(count==intervals and not mixed, "equal clocks")
    else:
        require(mixed>=2 and peak>0 and (not forced or mixed==count), "genuine mixed clocks")
    result, state = endpoint(it,n,events,end,scale)
    result.update(zip(("cell_closes","posts","mixed_posts","samples","riemann_calls","projections"),totals))
    result.update(events=events, syncs=intervals, mixed_intervals=mixed, pending_peak=peak,
                  min_density=density, min_pressure=pressure, worst_budget=budget, max_projection=residual,
                  scales=model[-5:])
    return result, state
