"""Reproduce the two matched intervals from lossless x and q transport packets."""
import argparse
import json
from pathlib import Path
import numpy as np

from check_tree import load, summarize
from tree_windows import TREES
from tree_case import inspect_clock, PARTICLES
from packet import SIZE, digest, require


def samples():
    pairs = load("../approaches/selection.json")["epochs"]["s2"]["pairs"]
    selected = [r for r in pairs if r["choice"]=="selected"]
    ids = {k:[(p["first"],p["second"]) for p in selected if p["direction"]==k]
           for k in ("inward","outward")}
    require([len(v) for v in ids.values()]==[14,5],"s2 pair selection")
    require(len({i for pairs in ids.values() for pair in pairs for i in pair})==38,"overlap")
    groups = {k:np.asarray(pairs).flatten()-1 for k,pairs in ids.items()}
    groups["box"] = slice(None)
    # Supplemental context only for the mechanism isolated in ../midpoint.
    groups["traced"] = np.asarray(load("continuous.json")["direct"]["plan"]["selected"])-1
    groups["target"] = np.asarray([246757-1])
    groups["neighbour"] = np.asarray([246758-1])
    for key,pairs in ids.items():
        for i,j in pairs:
            groups[f"{key}_{i}_{j}"] = np.asarray([i-1,j-1])
    return groups


def particles(raw,initial):
    require(len(raw)==PARTICLES and raw[:8]==initial[:8],"mass or count")
    result = np.frombuffer(raw,dtype="<f8",offset=8).reshape((SIZE,6))
    require(np.isfinite(result).all() and (result[:,:3]>=0).all() and (result[:,:3]<100).all(),
            "particle domain")
    return result


def read_packets(packets,initial,summary):
    first = particles(initial,initial)
    states = [{},{}]
    bins = {}
    for key,job in load("continuous.json").items():
        plan = job["plan"]
        report = json.loads(job["progress"])
        require(digest(initial)==plan["packed"],"initial state")
        middle = (packets/key/"restart.bin").read_bytes()
        final = (packets/key/"end.bin").read_bytes()
        require(digest(middle)==report["restart"] and digest(final)==report["end_packet"],
                "particle transport")
        states[0][key] = particles(middle[:PARTICLES],initial)
        states[1][key] = particles(final,initial)
        sidecar = middle[PARTICLES:]
        if not plan["hold"]:
            require(not sidecar,"ordinary state")
            continue
        require(digest(sidecar)==report["files"]["clock-0001.bin"],"restart packet")
        bins[key] = inspect_clock(sidecar,plan["theta"] is not None)
        positions = np.frombuffer(sidecar,dtype="<f8",offset=88+SIZE,count=3*SIZE)
        require(positions.tobytes()==first[:,:3].tobytes(),"previous opening coordinates")
        counts = [bins[key].count(i) for i in range(max(bins[key])+1)]
        require(counts==summary[key]["steps"][0]["bins"],"opening bin counts")
    require(bins["open"]==bins["direct"],"all opening proposals match")
    for a,b in (("plain","direct"),("plainquad","quad")):
        require(np.array_equal(states[0][a],states[0][b]),"unchanged first interval")
    return states,{key:sum(a!=b for a,b in zip(proposal,bins["direct"]))
                   for key,proposal in bins.items()}


def reference(path):
    finer = load("../midpoint/interventions.json")["finest"]
    base = load("continuous.json")["direct"]["plan"]
    p = finer["plan"]
    require(p["initial"]==base["initial"] and p["end"]==base["scales"][-1]
            and float(p["command"][6])==.00125/64 and p["command"][-3]==base["command"][-3],
            "finer clock")
    require(digest(path.read_bytes())==json.loads(finer["progress"])["files"]["particles-0001.csv"],
            "finer snapshot")
    fine = np.loadtxt(path,skiprows=1,delimiter=",",usecols=(2,3,4,8,9,10))
    require(fine.shape==(SIZE,6) and np.isfinite(fine).all(),"finer state")
    return fine


def residual(x,y):
    # At equal a, q = a v gives exactly the same relative RMS as v.
    difference = x-y
    dx = difference[:,:3]
    dx -= 100*np.rint(dx/100)
    x2 = np.sum(dx**2,axis=1)
    q2 = np.sum(difference[:,3:]**2,axis=1)
    qref = np.sum(y[:,3:]**2,axis=1)
    return dict(n=len(x),x_rms=np.sqrt(x2.mean()),x_max=np.sqrt(x2.max()),
                q_rms=np.sqrt(q2.mean()),v_relative=np.sqrt(q2.mean()/qref.mean()))


def reduce(packets,initial,finest):
    checked = summarize(True)["cases"]
    states,changed = read_packets(packets,initial.read_bytes(),checked)
    groups = samples()
    fine = reference(finest)
    result = {}
    for index,box in enumerate(states,1):
        for name,state in box.items():
            against = {"direct":box["direct"]}
            if name in TREES:
                against["open"] = box["open"]
            if index==2:
                against["finest"] = fine
            for control,ref in against.items():
                case = f"{index}/{name}/{control}"
                result[case] = {k:residual(state[selection],ref[selection]) for k,selection in groups.items()}
        error = result[f"{index}/open/direct"]["box"]
        require(error["x_rms"]/100<1e-10 and error["v_relative"]<1e-10,"open force trajectory")
    mask = {}
    retained = {k:{tuple(entry) for entry in v["steps"][1]["changes"]} for k,v in checked.items()}
    for key in TREES:
        mask[key] = dict(added=sorted(retained[key]-retained["direct"]),
                         removed=sorted(retained["direct"]-retained[key]))
    return dict(scores=result,opening_changes=changed,mask_changes=mask)


def table(summary):
    print("step","case","control","sample","N","x_rms_Mpc_h","x_max_Mpc_h","q_rms_km_s",
          "relative_velocity",sep="\t")
    for case,groups in sorted(summary["scores"].items()):
        for group,m in sorted(groups.items()):
            fields = (m[k] for k in ("x_rms","x_max","q_rms","v_relative"))
            print(*case.split("/"),group,m["n"],*(f"{v:.10e}" for v in fields),sep="\t")


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("packets",type=Path)
    cli.add_argument("initial",type=Path)
    cli.add_argument("finest",type=Path)
    cli.add_argument("--table",action="store_true")
    args = cli.parse_args()
    summary = reduce(args.packets,args.initial,args.finest)
    if args.table:
        table(summary)
    else:
        print(json.dumps(summary,indent=2,sort_keys=True,allow_nan=False))
