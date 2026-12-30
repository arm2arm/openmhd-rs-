"""One dependent REANA reduction of the bounded galaxy MPI controls."""
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import sys

N = 4096
WIDTH = 27 + 22*N + 8*64


def need(ok, what):
    if not ok:
        raise ValueError(what)


def read(path, tag):
    raw = Path(path).read_bytes()
    need(sha256(raw).hexdigest()==tag, "digest "+path)
    return raw


def groups(values):
    gas = values[27:27+22*N]
    dark = values[27+22*N:]
    need(sorted(gas[::22]) == list(range(64,64+N)), "missing cell")
    need(sorted(dark[::8]) == list(range(64)), "missing particle")
    need(min(gas[4::22])>0 and min(gas[6::22])>0 and min(gas[7::22])>0, "positivity")
    return dict(clock=values[:3], totals=values[3:10]+values[22:25],
        magnetic=values[10:22], divergence=values[25:27], dark=dark, ids=gas[::22],
        gas=[x for i,x in enumerate(gas) if 1 <= i%22 < 15],
        potential=[x for i,x in enumerate(gas) if 18 <= i%22 < 21],
        field=[x for i,x in enumerate(gas) if 15 <= i%22 < 18],
        heat=gas[21::22])


def physical(data, seed):
    rows = struct.unpack(f"<{2*WIDTH}d",data)
    need(all(map(math.isfinite,rows)), "nonfinite")
    states = []
    for i in range(2):
        section = rows[WIDTH*i:WIDTH*(i+1)]
        group = groups(section)
        need(section[1]==i+1 and section[0]==1e-4*(i+1), "step count")
        need(section[16]>0 if seed else section[16]==0, "magnetic energy")
        if not seed:
            for label in ("field", "potential", "heat", "divergence"):
                need(not any(group[label]), "zero "+label)
        states.append(group)
    return states


def compare(actual, reference):
    need(actual.keys()==reference.keys(), "layout")
    differences = {}
    for key, values in actual.items():
        expected = reference[key]
        need(len(values)==len(expected) and len(values)>0, "length "+key)
        if key in ("ids","clock"):
            need(values==expected, "discrete "+key)
        differences[key] = max(abs(a-b)/max(1.,abs(b)) for a,b in zip(values,expected))
    return differences


def table(manifest):
    guards = ("damage","stale","different","input","mesh","source","duplicate","strong","legacy")
    expected = {"invalid-"+a for a in guards}
    expected |= {prefix+"-"+tail for prefix in ("seed","zero") for tail in ("reference","1","2","3")}
    expected |= {"from-2-to-3","from-3-to-2"}
    need(expected == set(manifest["cases"]), "case list")
    states, records, profiles, rejected, hashes = {}, {}, [], [], {}
    for case, receipt in manifest["cases"].items():
        result = json.loads(read(case+".json",receipt["result"]))
        plan = result["plan"]
        need(receipt["workflow"]["status"]=="finished" and result["passed"], "case receipt")
        need(plan["binary"]["raw"]==manifest["binary"] and
             plan["source"]==manifest["revision"] and plan["case"]==case, "revision")
        need(result["plan_sha256"]==receipt["plan"]==
             sha256((json.dumps(plan,sort_keys=True,indent=2)+"\n").encode()).hexdigest(),"plan")
        need(plan["seed"] == (0. if case.startswith("zero-") else 1e-4), "field")
        if case.startswith("invalid-"):
            need(result["rejected"]==case[8:]==result["calls"][-1]["leg"],"guard")
            rejected.append(case[8:])
            continue
        reference = case.endswith("reference")
        restart = case.startswith("from-")
        counts = ([int(case[5]),int(case[-1])] if restart else
                  [1 if reference else int(case[-1])])
        calls = result["calls"]
        need(counts==[c["ranks"] for c in calls], "rank list")
        need([c["leg"] for c in calls]==(["stop","resume"] if restart else
                ["reference" if reference else "direct"]), "run mode")
        for leg,call in enumerate(calls):
            ranks=call["ranks"]
            need(len(call["profiles"])==ranks, "rank coverage")
            for r,stat in enumerate(call["profiles"]):
                layout = stat["layouts"]
                phases = stat["phases"]
                need(stat["rank"]==r, "rank number")
                report = dict(case=case,leg=leg+1,rank=r,ranks=ranks,
                              process_bytes=stat["peak_bytes"],epochs=call["epochs"],
                              step=phases["magnetic step"],gravity=phases["gravity"])
                if not reference:
                    need(layout and len(set(row[1] for row in layout))==1, "ownership")
                    report.update(owned=layout[0][1],max_field=max(row[2] for row in layout),
                                  max_ring=max(row[3] for row in layout))
                    for key in ("field input","field output","field rollback copy",
                                "gas divide","field divide","divided galaxy flow","gas unite","field unite"):
                        report[key]=phases[key]
                profiles.append(report)
        hashes[case]=result["physical"]
        states[case]=physical(read(case+".bin",hashes[case]),plan["seed"])
        records[case]=result["rows"]
    comparisons = {}
    for name in states:
        if name.endswith("reference"):
            continue
        ref = "zero-reference" if name.startswith("zero-") else "seed-reference"
        pairs = [compare(a,b) for a,b in zip(states[name],states[ref])]
        peak = max(max(s.values()) for s in pairs)
        row = dict(epochs=pairs,maximum=peak,passed=peak<=1e-11,bits=hashes[name]==hashes[ref])
        if name.startswith("from-"):
            direct="seed-"+name[-1]
            row["continuation_bits"]=hashes[name]==hashes[direct]
            row["continuation_error"]=max(compare(states[name][1],states[direct][1]).values())
            row["passed"] &= row["continuation_error"]<=1e-11
        comparisons[name]=row
    return dict(passed=all(r["passed"] for r in comparisons.values()),comparisons=comparisons,
                guards=sorted(rejected),source=manifest["revision"],binary=manifest["binary"],
                histories=records,profiles=profiles)


if __name__=="__main__":
    manifest=json.loads(read("cases.json",sys.argv[1]))
    read("compare.py",sys.argv[2])
    report=table(manifest)
    report.update(manifest=sys.argv[1],code=sys.argv[2])
    raw=(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n").encode()
    Path("comparison.json").write_bytes(raw)
    print("RESULT",sha256(raw).hexdigest(),report["passed"])
