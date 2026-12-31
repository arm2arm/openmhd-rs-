"""Reproduce the registered diagnostic flags and measured entropy contributions."""
import argparse
import csv
from math import expm1
from pathlib import Path
from statistics import mean

from matrix import BRANCHES, MODES, SEEDS, require
from readout import GAMMA, METHODS, PHASES, verify

BANDS=(.5,1.5,2.5,3.5)


def margin(point, jump, branch):
    """Conservative upper pressure from the three exact states, see AVERAGES.md."""
    r,p,_=jump
    f=(point["rho"]-1)/(r-1)
    if not 0 <= f <= 1:
        return None
    field=.8 if branch=="field" else 0.
    variance=f*(1-f)*(field*(r-1))**2
    ceiling=(1-f)*.6+f*p+(GAMMA-1)/2*(1-f+variance)
    return point["p"]/ceiling-1


def bounds(rows):
    for branch in BRANCHES:
        for mode in MODES:
            for event in PHASES:
                values=[]
                absent=outside=0
                for seed in SEEDS:
                    row=rows[branch,mode,seed]
                    for cell in row.cells.values():
                        if cell["band"]!=.5:
                            continue
                        point=cell["points"][event]
                        if point is None:
                            absent+=1
                            continue
                        v=margin(point,row.jump,branch)
                        if v is None:
                            outside+=1
                        else:
                            values.append(v)
                result=dict(branch=branch,mode=mode,phase=event,absent=absent,
                            outside=outside,within=len(values),above=sum(x>1e-10 for x in values))
                if values:
                    result.update(low=min(values),average=mean(values),high=max(values))
                yield result


def group(row,band,phase):
    tracks=[c for c in row.cells.values() if c["band"]==band]
    require(len(tracks)==128,"number of labels")
    entries=[c["points"][phase] for c in tracks if c["points"][phase] is not None]
    summary=dict(count=len(entries))
    if entries:
        summary.update({k:mean(p[k] for p in entries) for k in entries[0]})
        summary["K_error"]=mean(expm1(p["excess"]) for p in entries)
        summary["K_mae"]=mean(abs(expm1(p["excess"])) for p in entries)
        for k in METHODS:
            summary[k+"_above"]=summary[k+"_gas"]-summary["exact"]
        summary["reconstruction_mae"]=mean(abs(p["native_gas"]-p["donor_gas"]) for p in entries)
        summary["within"]=sum(abs(p["x"])<=p["travel"]+1e-12 for p in entries)
    return summary


def groups(rows):
    return {(branch,mode,seed,band,event):group(row,band,event)
            for (branch,mode,seed),row in rows.items()
            for band in BANDS for event in PHASES}


def flags(groups):
    for branch in BRANCHES:
        for mode in MODES:
            for event in PHASES:
                samples=[groups[branch,mode,s,.5,event] for s in SEEDS]
                status=dict(branch=branch,mode=mode,phase=event)
                if any(q["count"]!=128 for q in samples):
                    yield dict(status,complete=False,excess=False,sufficient=False)
                    continue
                excess=min(q["excess"] for q in samples)
                gas=min(q[k+"_above"] for q in samples for k in METHODS)
                yield dict(status,complete=True,excess=excess>=.01,sufficient=gas>=.01,
                           min_excess=excess,min_gas_margin=gas)


def report(rows,stats):
    print("Substeps",sum(len(r.steps) for r in rows.values()),
          "tracked IDs",sum(len(r.cells) for r in rows.values()))
    missing=sum(128-q["count"] for key,q in stats.items() if key[-2]<=1.5 and key[-1]=="POST")
    print("Missing inner crossings",missing)
    for k in sorted({k for r in rows.values() for k in r.worst}):
        print("max",k,max(r.worst.get(k,0) for r in rows.values()))
    for i,k in enumerate(("mass","momentum","energy","retries")):
        print("max endpoint", k,max(abs(r.checks[i]) for r in rows.values()))
    samples=[q for r in rows.values() for q in r.samples]
    for k in ("fit","face","ratio","linear"):
        print("max",k,max(q[k] for q in samples if k in q))
    for k in ("rho_min","p_min"):
        print("min",k,min(q[k] for q in samples))
    print("Nearest labels. Signed log units, each tile weighted equally")
    print("branch mesh event | exact L | L | A | G | donor G | heat | smallest excess | smallest G margin | excess | sufficient")
    for result in flags(stats):
        branch,mode,event=(result[k] for k in ("branch","mode","phase"))
        if not result["complete"]:
            print(branch,mode,event,"incomplete")
            continue
        sample=[stats[branch,mode,s,.5,event] for s in SEEDS]
        vals=[mean(p[k] for p in sample) for k in
              ("exact","log_k","native_advection","native_gas","donor_gas","heat")]
        print(branch,mode,event,*(f"{v:+.6f}" for v in vals),
              *(f'{result[k]:+.6f}' for k in ("min_excess","min_gas_margin")),
              result["excess"],result["sufficient"])
    print("Exact three-state pressure bound. Missing, outside density, within, above, minimum, mean, maximum")
    for row in bounds(rows):
        print(*(f"{v:+.6f}" if isinstance(v,float) else v for v in row.values()))


def export(rows,stats,folder):
    folder.mkdir(exist_ok=True,parents=True)
    data={name:[] for name in ("groups","outer","steps","cells")}
    data["flags"]=list(flags(stats))
    data["bounds"]=list(bounds(rows))
    for (branch,mode,seed),row in rows.items():
        ident=dict(branch=branch,mode=mode,seed=seed)
        for name,points in (("outer",row.samples),("steps",row.steps)):
            data[name].extend(dict(ident,**p) for p in points)
        for name,track in row.cells.items():
            member=dict(ident,id=name,band=track["band"],mass0=track["mass0"],log0=track["log0"])
            for event,pt in track["points"].items():
                data["cells"].append(dict(member,phase=event,observed=bool(pt),**(pt or {})))
    for (branch,mode,seed,band,event),p in stats.items():
        data["groups"].append(dict(branch=branch,mode=mode,seed=seed,band=band,phase=event,**p))
    for name,entries in data.items():
        with (folder/(name+".csv")).open("w",newline="") as handle:
            keys=dict.fromkeys(k for p in entries for k in p)
            out=csv.DictWriter(handle,fieldnames=keys)
            out.writeheader()
            out.writerows(entries)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv",type=Path)
    args=parser.parse_args()
    runs=verify()
    stats=groups(runs)
    report(runs,stats)
    if args.csv:
        export(runs,stats,args.csv)
