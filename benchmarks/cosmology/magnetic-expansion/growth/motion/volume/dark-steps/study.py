"""Independent clock reduction on the original moving-volume trajectory reader."""
import json
import lzma
import math
import sys
from plan import GRID, HERE, MODES, RUST, SOURCE, specs

sys.path.insert(0,str(HERE.parent))
import review as volume
from review import digest, m, require

IMAGE = "aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7"
N = 8
COUNT = N**3


def read(name):
    return volume.read(HERE/name)


def verify(job,args,solver,data):
    lines = job["receipt"].splitlines()
    actual = digest(data)
    require(job["image_sha256"]==IMAGE and job["inputs"]=={"solver":solver}
            and job["args"]==args and job["name"].endswith(".1")
            and job["cpu"]==job["threads"]==1 and job["memory"]=="2Gi"
            and lines[1:3]==["x86_64","1"] and "2147483648" in lines[3:5]
            and solver+"  solver" in lines and job["output_sha256"]==actual
            and lines[-2:]==["status 0",actual+"  progress"],job["name"])


def controls():
    data = read("controls.json")
    require(data["source"]==SOURCE and set(data["controls"])==set(RUST),"control build")
    names = set()
    for target,methods in RUST.items():
        jobs = data["controls"][target]
        solver = jobs["case0"]["inputs"]["solver"]
        require(set(jobs)=={f"case{i}" for i in range(len(methods))},"test count")
        for i,method in enumerate(methods):
            job = jobs[f"case{i}"]
            verify(job,["timeout","240","./solver","--exact",method,"--nocapture"],
                   solver,job["progress"].encode())
            require(f"test {method} ... ok" in job["progress"] and
                    "1 passed; 0 failed" in job["progress"],method)
            names.add(job["name"])
    require(len(names)==sum(map(len,RUST.values())),"duplicate test")
    return data["binary"]


def expected(norm,a,b,eta):
    # EdS, H(b)=b^(-3/2), softening=1/16. Compare elapsed and allowed
    # widths directly rather than using the logarithmic solver expression.
    width = math.log(b/a)
    limit = math.sqrt(2*eta/16*(a/b)**3/norm) if norm else math.inf
    level = 0
    while width>limit:
        width *= .5
        level += 1
        require(level<=8,"maximum clock depth")
    return level


def parse_clocks(raw,flags):
    lines = raw.decode("ascii").splitlines()
    records = ("SHORT_CLOCK","SHORT","RATES","FORCES","LEVEL")
    clocks = []
    ordinary = []
    for line in lines:
        if line.partition(" ")[0] in records:
            clocks.append(line.split())
        else:
            ordinary.append(line)
    steps = int(flags[-1])
    if flags[0]=="--"+GRID:
        require(not clocks,"unexpected short clock")
        return raw,[]
    stream = iter(clocks)
    head = next(stream)
    adaptive = flags[0]=="--dark-adaptive"
    if adaptive:
        eta = float(flags[1])
        require(len(head)==4 and head[:2]==["SHORT_CLOCK","adaptive"] and float(head[2])==eta and
                head[3]==flags[2],"adaptive parameters")
    else:
        require(head==["SHORT_CLOCK","uniform",flags[1]],"common parameters")
    bounds = [m.j.read(iter([line]),"ROW",i)
              for i,line in enumerate(x for x in ordinary if x.startswith("ROW "))]
    kicks = [m.j.read(iter([line]),"STEP",i+1)
             for i,line in enumerate(x for x in ordinary if x.startswith("STEP "))]
    slices = [list(map(float,x.split()[3:])) for x in ordinary if x.startswith("SLICE ")]
    history = []
    for step in range(1,steps+1):
        a,b = [r["a"] for r in bounds[step-1:step+1]]
        short,rates,forces = next(stream),next(stream),next(stream)
        require(short[:2]==["SHORT",str(step)] and len(short)==5 and
                rates[:2]==["RATES",str(step)] and len(rates)==3 and
                forces[:2]==["FORCES",str(step)] and len(forces)==COUNT+2,"step header")
        outer,kinetic,discrepancy = map(float,short[2:])
        bins = bytes.fromhex(rates[2])
        norms = list(map(float,forces[2:]))
        require(len(bins)==COUNT and all(0<=g and math.isfinite(g) for g in norms),"particle rates")
        requested = bytes(expected(g,a,b,eta) if adaptive else int(flags[1]) for g in norms)
        require(bins==requested,"acceleration bin replay")
        planes = slices[(step-1)*N:step*N]
        # Independent slice record gives acceleration along x. All transverse
        # forces cancel in the plane limit. Check every particle's norm.
        mismatch = max(abs(g-abs(planes[i%N][6]+planes[i%N][8])) for i,g in enumerate(norms))
        require(mismatch<1e-10,"full forces and plane accelerations disagree")
        levels = []
        for i in range(max(bins)+1):
            level = next(stream)
            require(level[:3]==["LEVEL",str(step),str(i)] and len(level)==11,"pair level")
            owners,pairs = map(int,level[3:5])
            change,work,absolute,error,net,impulse = map(float,level[5:])
            require(owners==bins.count(i) and pairs>=0 and (pairs==0)==(owners==0)
                    and all(map(math.isfinite,(change,work,absolute,error,net,impulse)))
                    and min(absolute,error,net,impulse)>=0 and abs(work)<=absolute+1e-12
                    and max(error,impulse,abs(change-work))<1e-12 and net<=1e-10,"level balance")
            levels.append(dict(owners=owners,kicks=pairs,kinetic=change,work=work,
                               absolute=absolute,error=error,net=net,impulse=impulse))
        require(abs(kinetic-math.fsum(k["kinetic"] for k in levels))<1e-12 and
                abs(discrepancy-math.fsum(k["error"] for k in levels))<1e-12 and
                abs(outer+kinetic-kicks[step-1]["dm_kick"])<1e-12,"particle work split")
        if "warm-guide" not in flags:
            require(not any(bins),"homogeneous bins")
        elif adaptive:
            require(len(set(bins))>=(3 if step==1 else 2),"mixed rates")
        changes = sum(u!=v for u,v in zip(bins,previous)) if step>1 else 0
        history.append(dict(step=step,levels=levels,mismatch=mismatch,outer=outer,
                            changed=changes,finest=2**max(bins)))
        previous = bins
    require(next(stream,None) is None,"extra rates")
    return ("\n".join(ordinary)+"\n").encode(),history


def audit_levels(history,adaptive):
    if not history:
        return None
    all_levels = [level for step in history for level in step["levels"]]
    rates = sorted({i for step in history for i,l in enumerate(step["levels"])
                    if l["absolute"]>0})
    totals = {k:math.fsum(level[k] for level in all_levels)
              for k in ("kinetic","work","absolute","error","impulse")}
    require(max(totals["error"],totals["impulse"],abs(totals["kinetic"]-totals["work"]))<1e-12,
            "accumulated short work")
    if adaptive:
        require(len(rates)>1,"work must occur on multiple levels")
    return dict(**totals,kicks=sum(l["kicks"] for l in all_levels),
                changes=sum(s["changed"] for s in history),work_levels=rates,
                max_net_force=max(l["net"] for l in all_levels),
                max_norm_error=max(s["mismatch"] for s in history),
                finest_intervals=sum(s["finest"] for s in history),
                opening=[l["owners"] for l in history[0]["levels"]],
                closing=[l["owners"] for l in history[-1]["levels"]])


def endpoint(body):
    tail = body.rsplit(b"CELLS 512\n",1)[1]
    stream = iter(tail.decode().splitlines())
    return {tag:[m.j.read(stream,tag,i) for i in range(COUNT)] for tag in ("GAS","DM")}


def evaluate(key,flags,job,binary):
    raw = lzma.decompress((HERE/"rows"/(key+".xz")).read_bytes())
    verify(job,["timeout","900","./solver",*flags],binary,raw)
    body,history = parse_clocks(raw,flags)
    steps = int(flags[-1])
    name = "warm-guide" if "warm-guide" in flags else flags[-2]
    if key.startswith("stock"):
        original = GRID+f"-warm-guide-8-{steps}"
        meta = volume.read(HERE.parent/"rows/provenance.json")
        old = m.authenticate(HERE.parent/"rows",original,meta["runs"][original],meta["solver"],
                             (GRID,name,N,steps))
        require(m.g.equal_null(old,body),"original physical rows")
    prior = volume.evaluate(body,GRID,name,N,steps)
    require(prior["passed"],str(prior["failures"][:5]))
    info = {k:prior[k] for k in ("maxima","totals","endpoint_defect","absolute_defect","max_cfl","slab")}
    if prior["rows"]:
        row = prior["rows"][-1]
        info["growth"] = {k:row["growth"][k] for k in ("gas","dm")}
        info["amplitude"] = {k:row["modes"][k][0]["amplitude"] for k in ("gas","dm")}
    info["restart_checks"] = len(prior["checkpoints"])
    info["short"] = audit_levels(history,name=="warm-guide" and flags[0]=="--dark-adaptive")
    return info,endpoint(body)


def difference(first,second):
    out = {}
    for kind in ("GAS","DM"):
        for channel in (("x","q","g") if kind=="DM" else ("x","q","g","B")):
            def vector(r):
                if channel=="x":
                    return m.j.vector(r)
                if kind=="GAS" and channel=="q":
                    return [v/r["m"] for v in m.j.vector(r,"j")]
                return m.j.vector(r,channel)
            def square(a,b):
                diff = [u-v for u,v in zip(vector(a),vector(b))]
                if channel=="x":
                    diff = [math.remainder(v,1.) for v in diff]
                return math.hypot(*diff)**2
            out[kind+"_"+channel] = math.sqrt(math.fsum(square(a,b) for a,b in
                                                   zip(first[kind],second[kind],strict=True))/COUNT)
    return out


def reduce(only=False):
    binary = controls()
    cases,endpoints = {},{}
    names = set()
    for preflight in ([True] if only else [True,False]):
        jobs = read("preflight.json" if preflight else "warm.json")
        plans = specs(preflight)
        require(set(jobs)==set(plans),"trajectory inventory")
        for key,flags in plans.items():
            state,values = evaluate(key,flags,jobs[key],binary)
            names.add(jobs[key]["name"])
            cases[key],endpoints[key] = state,values
    require(len(names)==len(cases),"duplicate trajectory")
    doubled = {}
    for mode in (["stock"] if only else ["stock",*MODES]):
        states = [cases[f"{mode}-{s}"] for s in (32,64)]
        ratios = {k:abs(states[0]["amplitude"][k]/states[1]["amplitude"][k]-1) for k in ("gas","dm")}
        require(max(ratios.values())<.001,"growth under clock doubling")
        doubled[mode] = ratios
        if not only:
            for s in (32,64):
                key = f"{mode}-{s}"
                for oracle in ("stock","reference"):
                    cases[key]["vs_"+oracle] = difference(endpoints[key],endpoints[f"{oracle}-{s}"])
                if mode=="common":
                    require(max(cases[key]["vs_stock"]["DM_"+k] for k in ("x","q"))<1e-10,
                            "factorization limit")
    return dict(cases=cases,doubled=doubled)


if __name__=="__main__":
    print(json.dumps(reduce("--preflight" in sys.argv),indent=2,sort_keys=True,allow_nan=False))
