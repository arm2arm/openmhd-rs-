"""Reconcile both epochs and report RMS position and momentum differences."""
import argparse
import csv
import gzip
import json
from math import fsum, hypot, sqrt, remainder
from pathlib import Path

from roster import baselines, select, preflight, verify, load, plans, MODES, REFERENCES, MID, HERE
from crossing import inventory
from packet import SIZE, digest, require

TRIALS = ("refresh", *MODES, "finer")


def check_cases():
    cases = baselines()
    selection = load("selection.json")
    require(selection == select(cases), "unregistered pair sample")
    extra = load("interventions.json")
    require(set(selection["jobs"]) == set(extra), "case inventory")
    binary = preflight()
    specs = dict(plans())
    for k,j in extra.items():
        data, states, pairs, report = cases[k] = verify(binary, j, k, specs[k])
        a, b, _, base = cases[k[:2]+"-refresh"]
        if k[3:] in MODES:
            require(report["midpoint"] == base["midpoint"] and data["points"] == a["points"]
                    and data["crossings"] == a["crossings"] and inventory(data)[:4] == inventory(a)[:4]
                    and all(rows[0] == b[i][0] for i, rows in states.items()), "midpoint disagreement")
        for i, rows in states.items():
            require(all(rows[0][f] == b[i][0][f] for f in ("x0", "q0", "start", "g0", "pm0"))
                    and [r["end"] for r in rows] == [r["end"] for r in b[i]], "matched times")
    archived = json.loads((MID/"interventions.json").read_bytes())
    for key in REFERENCES:
        report = json.loads(archived[key]["progress"])
        raw = (MID/"traces"/(key+".json.gz")).read_bytes()
        require(digest(raw) == report["trace"], "prior reference")
        cases["s2-"+key] = json.loads(gzip.decompress(raw)), {}, {}, report
    return cases, selection


def endpoint(folder, key, report):
    import numpy as np
    if key in ("s2-finer", "s2-finest"):
        path = folder/"native"/key[3:]/"native/particles-0001.csv"
        require(digest(path.read_bytes()) == report["files"][path.name], "original CSV " + key)
        raw = np.loadtxt(path, skiprows=1, delimiter=",")
        require(np.array_equal(raw[:, 0], np.arange(1,SIZE+1)) and (raw[:,1] == raw[0,1]).all(),
                "reference roster")
        mass = raw[0,1]
        values = raw[:,[2,3,4,8,9,10]]
    else:
        packet = (folder/"end"/key/"end.bin").read_bytes()
        require(digest(packet) == report["end_packet"], "endpoint " + key)
        raw = np.frombuffer(packet, dtype="<f8")
        mass = raw[0]
        values = raw[1:].reshape(SIZE,6)
    require(np.isfinite(values).all() and mass > 0, "nonfinite endpoint")
    return mass,values


def work(data):
    clock = list(csv.DictReader(data["block_timesteps.csv"].splitlines()))
    total = sum(int(r["pair_kicks"]) for r in clock)
    latter = sum(int(r["pair_kicks"]) for r in clock if int(r["step"]) == 2)
    return dict(total=total, second=latter)


def box(sets):
    import numpy as np
    result = {}
    for key in TRIALS:
        residual = sets[key] - sets["finest"]
        residual[:,:3] -= 100.*np.rint(residual[:,:3]/100.)
        result[key] = {f: sqrt(float(np.square(vector).sum())/SIZE)
                       for f,vector in (("x",residual[:,:3]), ("q",residual[:,3:]))}
    return result


def retain(folder, cases, selection):
    output = {}
    for phase, group in selection["epochs"].items():
        if not group["pairs"]:
            continue
        sets, count = {}, {}
        masses = set()
        for tag in (*TRIALS,"finest"):
            key = phase+"-"+tag
            lookup = key if key in cases else phase+"-refresh"
            data, states, _, report = cases[lookup]
            mass, values = endpoint(folder, lookup, report)
            for i, rows in states.items():
                require(values[i-1].tolist() == rows[-1]["x1"]+rows[-1]["q1"], "sparse endpoint")
            sets[tag] = values
            count[tag] = work(data)
            masses.add(mass)
        require(len(masses)==1, "mass mismatch")
        keep = sorted({i for pair in group["pairs"] for i in (pair["first"],pair["second"])})
        cut = {tag:{str(i): rows[i-1].tolist() for i in keep} for tag,rows in sets.items()}
        output[phase] = dict(box=box(sets), work=count, endpoints=cut)
    return output


def separation(a, b):
    return dict(x=hypot(*(remainder(u-v, 100.) for u,v in zip(a[:3],b[:3]))),
                q=hypot(*(u-v for u,v in zip(a[3:],b[3:]))))


def compare(rows):
    results = {}
    for tag in TRIALS:
        results[tag] = {f:sqrt(fsum(row[tag][f]**2 for row in rows)/len(rows)) for f in ("x","q")}
    return results


def describe(set_result):
    return {tag:{**v, "x_ratio":v["x"]/set_result["refresh"]["x"],
                      "q_ratio":v["q"]/set_result["refresh"]["q"]} for tag,v in set_result.items()}


def summarize(data, selection, cases):
    result = dict(epochs={}, largest_drift=max(r["momentum_error"] for _,_,_,r in cases.values()))
    combined = {k:[] for k in MODES}
    for epoch, group in data.items():
        keep = []
        end = group["endpoints"]
        for p in selection["epochs"][epoch]["pairs"]:
            scores = compare([{t:separation(end[t][str(i)],end["finest"][str(i)]) for t in TRIALS}
                              for i in (p["first"],p["second"])])
            row = dict(p, scores=describe(scores))
            keep.append(row)
            if p["choice"] == "selected":
                combined[p["direction"]].append(scores)
        independent = {k:[p["scores"] for p in keep
                           if p["direction"] == k and p["choice"] == "selected"] for k in MODES}
        work_data = {}
        for tag,count in group["work"].items():
            lookup = epoch+"-"+tag
            actual = cases[lookup] if lookup in cases else cases[epoch+"-refresh"]
            require(work(actual[0]) == count, "scheduled work")
            work_data[tag] = {**count, "ratio":count["total"]/group["work"]["refresh"]["total"]}
        result["epochs"][epoch] = dict(pairs=keep, box=describe(group["box"]), work=work_data,
                selected={k:describe(compare(rows)) if rows else None for k,rows in independent.items()})
    result["combined"] = {}
    for k,rows in combined.items():
        counts = {tag:{f:dict(better=sum(s[tag][f] < s["refresh"][f] for s in rows),
                             worse=sum(s[tag][f] > s["refresh"][f] for s in rows),
                             same=sum(s[tag][f] == s["refresh"][f] for s in rows))
                      for f in ("x","q")} for tag in TRIALS[1:]}
        result["combined"][k] = dict(pairs=len(rows), counts=counts,
                                     values=describe(compare(rows)) if rows else None)
    return result


def table(summary):
    print("epoch","group","case","dx_pc_h","x_ratio","dq_km_s","q_ratio",sep="\t")
    def write(epoch,name,values):
        if values:
            for tag,v in values.items():
                print(epoch, name, tag, *(f"{value:.12g}" for value in (1e6*v["x"],v["x_ratio"],
                                               v["q"],v["q_ratio"])), sep="\t")
    for epoch,group in summary["epochs"].items():
        write(epoch,"box",group["box"])
        for k,rows in group["selected"].items():
            write(epoch,k,rows)
        for row in group["pairs"]:
            if row["choice"] == "selected":
                write(epoch, f'{row["first"]}-{row["second"]}', row["scores"])
    for k,item in summary["combined"].items():
        write("combined",k,item["values"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--native",type=Path)
    mode.add_argument("--table",action="store_true")
    args = cli.parse_args()
    cases, selection = check_cases()
    if args.native:
        print(json.dumps(retain(args.native,cases,selection), sort_keys=True, allow_nan=False))
    else:
        data = json.loads(gzip.decompress((HERE/"endpoints.json.gz").read_bytes()))
        result = summarize(data, selection, cases)
        if args.table:
            table(result)
        else:
            print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
