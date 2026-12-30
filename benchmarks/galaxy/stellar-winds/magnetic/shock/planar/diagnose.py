"""Reproduce the fixed screens and export signed budgets and absolute errors."""
import argparse
import csv
from math import sqrt
from pathlib import Path
from statistics import mean

from snapshots import (BANDS,CASES,COLUMNS,EVENTS,MODES,SEEDS,STAGES,V,
                       check,require,verify)

PAIRS=(("original","average"),("original","mirror"),("mirror","impulse"))


def groups(row,band,event):
    members=[c for c in row.cells.values() if c["band"]==band]
    require(len(members)==128, "column pair size")
    values=[c["points"][event] for c in members]
    result={k:mean(p[k] for p in values) for k in ("t","travel","fraction","L","mae","square",
                                                    "density","pressure","rho","rho_ref","p","p_ref")}
    result["rms"]=sqrt(result.pop("square"))
    result["downstream"]=sum(p["fraction"]>1-1e-10 for p in values)
    for k in ("pressure","density"):
        result[k+"_mae"]=mean(abs(p[k]) for p in values)
    for j,k in enumerate(COLUMNS):
        result[k]=mean(p["error"][j]*(c["sign"] if k=="px" else 1)/V
                       for p,c in zip(values,members))
        result[k+"_mae"]=mean(abs(p["error"][j])/V for p in values)
    return result


def budget(row,band,event):
    members=[c for c in row.cells.values() if c["band"]==band]
    parts={}
    for stage in ("initial",*STAGES,"final"):
        points=[]
        for c in members:
            start=c["points"]["ZERO"]
            q=c["points"][event]
            if stage=="initial":
                term=[v/V for v in start["error"]]
            elif stage=="final":
                term=[v/V for v in q["error"]]
            else:
                term=list(q["terms"][stage])
            term[1]*=c["sign"]
            points.append(term)
        parts[stage]={k:mean(col) for k,col in zip(COLUMNS,zip(*points))}
        parts[stage].update({k+"_mae":mean(map(abs,col)) for k,col in zip(COLUMNS,zip(*points))})
    return parts


def decisions(rows):
    for base,new in PAIRS:
        for mode in MODES:
            for seed in SEEDS:
                def errors(variant):
                    vals=rows[variant,mode,seed].steps
                    sample=next(v for v in vals if v["travel"]>=2.)["bands"]
                    return sample[.5]["mae"],mean(sample[b]["mae"] for b in BANDS[1:])
                a,rest=errors(base)
                b,other=errors(new)
                gain=1-b/a
                penalty=other-rest
                yield dict(baseline=base,candidate=new,mode=mode,seed=seed,
                           reference_mae=a,trial_mae=b,relative_reduction=gain,
                           other_change=penalty,accepted=gain>=.2 and penalty<=.005)


def report(rows):
    print("Substeps",sum(len(q.steps) for q in rows.values()),"labels",sum(len(q.cells) for q in rows.values()))
    for k in sorted({k for r in rows.values() for k in r.worst}):
        print("max",k,max(q.worst.get(k,0) for q in rows.values()))
    for i,k in enumerate(("mass","momentum","energy","min density","min pressure","retries")):
        print("endpoint",k,(min if i in (3,4) else max)(abs(r.checks[i]) for r in rows.values()))
    print("Nearest-pair L MAE, density and pressure bias at two spacings")
    for mode in MODES:
        for variant in CASES:
            sample=[rows[variant,mode,s] for s in SEEDS]
            values=[groups(row,.5,"TWO") for row in sample]
            print(mode,variant,*(f"{mean(q[k] for q in values):+.6f}" for k in ("mae","density","pressure")))
    flags=list(decisions(rows))
    for base,new in PAIRS:
        for mode in MODES:
            cases=[q for q in flags if q["candidate"]==new and q["mode"]==mode]
            print(mode,new,"vs",base,"PASS" if all(q["accepted"] for q in cases) else "FAIL",
                  "nearest gain (%)",*(f'{100*q["relative_reduction"]:+.3f}' for q in cases),
                  "other change",*(f'{q["other_change"]:+.6f}' for q in cases))


def export(rows,directory):
    directory.mkdir(parents=True,exist_ok=True)
    data={name:[] for name in ("cases","trajectory","snapshots","budgets","cells")}
    data["screens"]=list(decisions(rows))
    for (variant,mode,seed),row in rows.items():
        identity=dict(variant=variant,mode=mode,seed=seed)
        plane=row.plane[2]/row.plane[1] if row.plane else None
        data["cases"].append(dict(identity,substeps=len(row.steps),t=float(row.switch[0]),
                                  mixed=row.geometry[0],initial_pressure=plane,**row.worst))
        for i,step in enumerate(row.steps):
            for band,values in step["bands"].items():
                data["trajectory"].append(dict(identity,step=i+1,t=step["t"],dt=step["dt"],
                                               travel=step["travel"],band=band,**values))
        for event in EVENTS:
            for band in BANDS:
                group=dict(identity,event=event,band=band)
                metrics=groups(row,band,event)
                data["snapshots"].append(dict(group,**metrics))
                if event=="ZERO":
                    continue
                entries=budget(row,band,event)
                for k in COLUMNS:
                    check({},"paired "+k,entries["final"][k]-sum(entries[s][k] for s in ("initial",*STAGES)))
                for stage,values in entries.items():
                    data["budgets"].append(dict(group,stage=stage,**values))
        for name,cell in row.cells.items():
            for event,p in cell["points"].items():
                entry=dict(identity,id=name,band=cell["band"],sign=cell["sign"],event=event)
                for k,v in p.items():
                    if k=="terms":
                        continue
                    if k=="sweep":
                        entry.update({"swept_"+name_:x for name_,x in zip(STAGES,v)})
                    elif isinstance(v,tuple):
                        entry.update({k+"_"+field:x for field,x in zip(COLUMNS,v)})
                    else:
                        entry[k]=v
                data["cells"].append(entry)
    for name,entries in data.items():
        with (directory/(name+".csv")).open("w",newline="") as out:
            writer=csv.DictWriter(out,fieldnames=dict.fromkeys(k for p in entries for k in p))
            writer.writeheader()
            writer.writerows(entries)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv",type=Path)
    args=parser.parse_args()
    runs=verify()
    report(runs)
    if args.csv:
        export(runs,args.csv)
