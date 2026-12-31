"""One REANA trajectory, validating the state, optional companion and all log rows."""
import csv
import gzip
import json
import math
from pathlib import Path
import resource
import struct
import subprocess
import time

from packet import SIZE, compact, digest, require, restore

PARTICLES = 8+SIZE*48
CLOCK = 120+SIZE*25
LOGS = ("block_timesteps.csv","block_trace.csv","block_impulses.csv","crossings.csv","tree_kicks.csv")


def small(plan):
    n = 3+int(plan["hold"])*(1+int(plan["theta"] is not None))
    return (*LOGS[:n],"configuration.txt","snapshots.csv")



def normalized(data, first, last):
    # Rebase only the PM step index. Leave all formatted numerical values intact.
    result = {}
    for name in LOGS:
        if name not in data:
            continue
        header,*rows = data[name].splitlines()
        values = [header]
        for row in rows:
            step,tail = row.split(",",1)
            if first <= int(step) <= last:
                if name == "crossings.csv":
                    compared,enter,leave,ns,ids = tail.split(",")
                    require(int(ns)>=0,"preparation time")
                    tail = ",".join((compared,enter,leave,"-",ids))
                values.append(str(int(step)-first+1)+","+tail)
        result[name] = digest(("\n".join(values)+"\n").encode())
    return result


def inspect_clock(raw, tree):
    require(len(raw)==CLOCK and raw[:16]==b"OPENMHD-RESTART\0" and raw[16:24]==(b"C1TRC001" if tree else b"C1CLK001")
            and struct.unpack_from("<Q",raw,24)[0]==len(raw)-64 and digest(raw[:-32])==raw[-32:].hex(),
            "companion envelope")
    require(struct.unpack_from("<Q",raw,32)[0]==32 and struct.unpack_from("<Q",raw,80)[0]==SIZE
            and abs(struct.unpack_from("<d",raw,72)[0]-.00125)<1e-14, "companion header")
    proposals = raw[88:88+SIZE]
    require(max(proposals)<=12,"invalid proposal")
    return proposals


def validate(plan,data):
    require(set(data)==set(small(plan)),"log inventory")
    scales = plan["scales"]
    steps = len(scales)-1
    split = "resume" in plan
    tree = plan["theta"] is not None
    if plan["expected_logs"]:
        require(normalized(data,1,steps)==plan["expected_logs"],"clock, trace or mask disagreement")
    cfg = dict(row.split("=",1) for row in data["configuration.txt"].splitlines())
    if tree:
        require(cfg["model"]=="flat-lambda-cdm-treepm-quadrupole-tsc-v1"
                and float(cfg["opening_theta"])==plan["theta"] and cfg["tree_lanes"]=="4","tree")
    rule = ("tree" if tree else "direct")+"-bidirectional-v1"
    require(cfg.get("crossing_delay")== (rule if plan["hold"] else None),"clock option")
    snapshots = list(csv.DictReader(data["snapshots.csv"].splitlines()))
    require(len(snapshots)==len(scales) and all(int(row["snapshot"])==int(row["step"])==i
            and float(row["scale_factor"])==scales[i] for i,row in enumerate(snapshots)),"epochs")
    clock,trace,impulses = [list(csv.DictReader(data[k].splitlines())) for k in LOGS[:3]]
    masks = list(csv.DictReader(data["crossings.csv"].splitlines())) if plan["hold"] else [None]*steps
    work = list(csv.DictReader(data["tree_kicks.csv"].splitlines())) if tree and plan["hold"] else [None]*steps
    require(len(work)==steps,"tree work rows")
    require(len(masks)==steps and all(1<=int(row["step"])<=steps for row in clock+trace+impulses),
            "PM steps")
    result = []
    for step,mask in enumerate(masks,1):
        compare = step>1 or split
        if mask:
            require(int(mask["step"])==step and mask["compared"]==str(compare).lower(),"opening history")
        bins = [r for r in clock if int(r["step"])==step]
        require(1<len(bins)<=13 and all(int(r["bin"])==i and int(r["particles"])>=0
                and int(r["pair_kicks"])>=0 and int(r["mesh_evaluations"])==2-int(compare or tree)
                and int(r["finest_intervals"])==2**(len(bins)-1)
                and float(r["scale_start"])==scales[step-1] and float(r["scale_end"])==scales[step]
                for i,r in enumerate(bins)) and sum(int(r["particles"]) for r in bins)==SIZE,"clock")
        require(sum(int(r["particles"])>0 for r in bins)>1,"mixed bins")
        changes = [list(map(int,x.split(":"))) for x in mask["retained"].split("|") if x] if mask else []
        require(all(0<i<=SIZE and 0<=b<c<len(bins) for i,b,c in changes)
                and [i for i,_,_ in changes]==sorted({i for i,_,_ in changes}),"hold list")
        selected = [int(r["id"]) for r in trace if int(r["step"])==step]
        kicks = [(int(r["id"]),int(r["pair_bin"])) for r in impulses if int(r["step"])==step]
        require(selected==plan["selected"] and kicks==[(i,b) for i in selected for b in range(len(bins))],
                "trace inventory")
        kicks = [int(r["pair_kicks"]) for r in bins]
        scheduled = sum(kicks)
        exact,groups = (None,None) if tree else (scheduled,0)
        if work[step-1]:
            row = work[step-1]
            exact,groups = int(row["exact_pair_kicks"]),int(row["accepted_group_kicks"])
            require(int(row["step"])==step and 0<=exact<=scheduled and groups>=0 and
                    (groups==0)==(exact==scheduled) and (plan["theta"]!=0 or groups==0),"tree accounting")
        result.append(dict(inward=int(mask["inward"]) if mask else None,
                           outward=int(mask["outward"]) if mask else None,held=len(changes),
                           bins=[int(r["particles"]) for r in bins],changes=changes,
                           scheduled=scheduled,kicks=kicks,exact=exact,groups=groups))
    return result


def run(plan):
    from adaptive_run import snapshot
    packed = Path("packed.bin").read_bytes()
    require(digest(packed)==plan["packed"],"input digest")
    if "resume" in plan:
        sidecar = packed[PARTICLES:]
        inspect_clock(sidecar,True)
        require(digest(sidecar)==plan["resume"],"input companion")
        Path("resume.bin").write_bytes(sidecar)
    else:
        require(len(packed)==PARTICLES,"ordinary input")
    scales = plan["scales"]
    start = restore(packed[:PARTICLES],scales[0])
    require(digest(start)==plan["initial"],"native input digest")
    Path("initial.csv").write_bytes(start)
    Path("epochs").write_text("".join(str(a)+"\n" for a in scales[1:]))
    before = time.perf_counter()
    subprocess.run(plan["command"], timeout=900, check=True)
    wall = time.perf_counter()-before
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    folder = Path("native")
    data = {f:(folder/f).read_text() for f in small(plan)}
    rows = validate(plan,data)
    files = {f:digest(text.encode()) for f,text in data.items()}
    drift = []
    for i,epoch in enumerate(scales):
        path = folder/f"particles-{i:04}.csv"
        files[path.name] = digest(path.read_bytes())
        with path.open() as stream:
            roster,momentum,norm = snapshot(stream,epoch)
        if i==0:
            previous,q0,base = roster,momentum,norm
            continue
        error = math.dist(q0,momentum)/base
        require(previous==roster and error<1e-10,"particle identity, mass or net momentum")
        drift.append(error)
        if not plan["hold"]:
            continue
        path = folder/f"clock-{i:04}.bin"
        companion = path.read_bytes()
        files[path.name] = digest(companion)
        proposal = inspect_clock(companion,plan["theta"] is not None)
        applied = bytearray(proposal)
        for key,new,held in rows[i-1]["changes"]:
            require(proposal[key-1]==new,"unmodified proposal")
            applied[key-1] = held
        require([applied.count(b) for b in range(max(applied)+1)]==rows[i-1]["bins"],"applied bins")
    require(plan["originals"].items()<=files.items(),"native or companion mismatch")
    report = dict(key=plan["key"], binary=digest(Path("solver").read_bytes()),files=files,
                  drift=drift, wall_seconds=wall, user_seconds=usage.ru_utime,
                  system_seconds=usage.ru_stime, peak_kib=usage.ru_maxrss)
    if "resume" not in plan:
        packed = compact((folder/"particles-0001.csv").read_bytes())
        require(digest(restore(packed,scales[1]))==files["particles-0001.csv"], "midpoint round trip")
        packet = packed+((folder/"clock-0001.bin").read_bytes() if plan["hold"] else b"")
        end = compact((folder/"particles-0002.csv").read_bytes())
        require(digest(restore(end,scales[2]))==files["particles-0002.csv"], "end round trip")
        Path("end.bin").write_bytes(end)
        report["end_packet"] = digest(end)
        Path("restart.bin").write_bytes(packet)
        report["restart"] = digest(packet)
    archive = gzip.compress(json.dumps(data,sort_keys=True).encode(),compresslevel=6,mtime=0)
    Path("trace.json.gz").write_bytes(archive)
    print(json.dumps(dict(report,trace=digest(archive)),sort_keys=True))


if __name__=="__main__":
    run(json.loads(Path("plan.json").read_bytes()))
