"""Reconcile both epochs, solver cost, all previously selected pairs and all particles."""
import argparse
import csv
import gzip
import json
from math import fsum, sqrt
from pathlib import Path

from schedule import HERE, OLD, plans, encode
from measure_clock import validate
from audit import check
from case import NATIVE
from packet import SIZE, digest, require
from score import check_cases, endpoint, work, separation, describe, table

TAGS = ("refresh","inward","outward","both","finer")
MODES = ("inward","outward")
SOURCE = "fbe9ee8466aabf08bf12babee514a79b08ebfae4"


def load(name):
    return json.loads((HERE/name).read_bytes())


def preflight():
    meta = load("controls.json")
    require(meta["source"] == SOURCE, "clock source")
    methods = []
    for jobs in meta["controls"].values():
        require(len({job["inputs"]["solver"] for job in jobs.values()}) == 1, "harness")
        for job in jobs.values():
            method = job["args"][4]
            check(job, ["timeout","240","./solver","--exact",method,"--nocapture"],
                  {"solver":job["inputs"]["solver"]},1,"2Gi")
            require("test " + method + " ... ok" in job["progress"]
                    and "test result: ok. 1 passed; 0 failed" in job["progress"],method)
            methods.append(method)
    expected = {"block::crossing::tests::" + case for case in (
        "opposite_crossings_include_the_periodic_seam","tied_and_shared_fast_members_are_held_once",
        "a_crossing_alone_never_blocks_a_faster_proposal","rejected_step_preserves_one_reciprocal_delay",
        "changed_and_ordinary_steps_reset_history")}
    expected.add("block_trace::tests::sparse_box_keeps_the_native_files_and_orders_samples")
    expected.add("block::endpoint_tests::slower_particle_records_the_faster_pair_clock_across_the_seam")
    expected.add("block::endpoint_tests::tree_endpoint_drift_retry_and_global_step")
    require(len(methods)==len(expected) and set(methods)==expected,"controls")
    return meta["binary"]


def verify(binary,job,plan):
    key = plan["key"]
    require(job["plan"] == plan, "case plan " + key)
    inputs = {"solver":binary, "plan.json":digest(encode(plan)), "packed.bin":plan["packed"],
              "adaptive_run.py":digest((HERE.parents[2]/"adaptive_run.py").read_bytes()),
              "measure_clock.py":digest((HERE/"measure_clock.py").read_bytes())}
    inputs.update({f:digest((OLD/f).read_bytes()) for f in ("packet.py","case.py")})
    check(job,["timeout","960","python3","-B","measure_clock.py"],inputs,8,"20Gi")
    report = json.loads(job["progress"])
    packet = (HERE/"traces"/(key+".json.gz")).read_bytes()
    require(report["key"] == key and report["binary"] == binary
            and report["trace"] == digest(packet) and 0 <= report["momentum_error"] < 1.e-10
            and set(report["files"]) == set(NATIVE) and len(report["end_packet"]) == 64
            and plan["originals"].items() <= report["files"].items()
            and min(report[k] for k in ("user_seconds","system_seconds","wall_seconds","peak_kib")) > 0,
            "receipt " + key)
    data = json.loads(gzip.decompress(packet))
    require(all(digest(data[f].encode())==report["files"][f] for f in NATIVE[:3]), "native logs")
    return data, validate(plan,data), {}, report


def cases():
    binary = preflight()
    ordinary = load("baselines.json")
    experiments = load("interventions.json")
    require(set(ordinary)=={"s1-refresh","s2-refresh"} and set(experiments)=={"s1-both","s2-both"},
            "run inventory")
    jobs = {**ordinary,**experiments}
    previous,selection = check_cases()
    for key,plan in plans():
        current = verify(binary,jobs[key],plan)
        base = previous[key[:2]+"-refresh"]
        if key in ordinary:
            require(current[1] == base[1] and current[3]["files"] == base[3]["files"]
                    and current[3]["end_packet"] == base[3]["end_packet"], "unchanged baseline")
        else:
            require(all(states[0] == base[1][i][0] and states[1]["end"] == base[1][i][1]["end"]
                        for i,states in current[1].items()), "changed initial half")
        previous[key] = current
    return previous,selection


def retain(previous,current,records,selection):
    import numpy as np
    retained = {}
    for epoch,group in selection["epochs"].items():
        fields = {}
        masses = set()
        for tag in (*TAGS,"finest"):
            key = epoch+"-"+tag
            where = current if tag in ("both","refresh") else previous
            _,states,_,report = records[key]
            mass,values = endpoint(where,key,report)
            masses.add(mass)
            for i,rows in states.items():
                require(values[i-1].tolist() == rows[-1]["x1"]+rows[-1]["q1"], "trace agreement")
            fields[tag] = values
        require(len(masses)==1,"mass agreement")
        keep = sorted({i for pair in group["pairs"] for i in (pair["first"],pair["second"])})
        cut = {t:{str(i):v[i-1].tolist() for i in keep} for t,v in fields.items()}
        box = {}
        squared = {}
        for tag in TAGS:
            residual = fields[tag] - fields["finest"]
            residual[:,:3] -= 100.*np.rint(residual[:,:3]/100.)
            vectors = {"x":residual[:,:3], "q":residual[:,3:]}
            box[tag] = {k:sqrt(float(np.square(v).sum())/SIZE) for k,v in vectors.items()}
            if tag in ("refresh","both"):
                squared[tag] = {k:np.square(v).sum(axis=1) for k,v in vectors.items()}
        # Exploratory decomposition after the primary RMS reduction. Include
        # every crossing participant, even those excluded from the sample.
        masks = np.zeros(SIZE,dtype=bool)
        masks[np.array(keep)-1] = True
        individual = {}
        for k,before in squared["refresh"].items():
            after = squared["both"][k]
            change = np.sqrt(after)-np.sqrt(before)
            worst = int(change.argmax())
            best = int(change.argmin())
            gain = before-after
            individual[k] = dict(improved=int((change<0).sum()),worse=int((change>0).sum()),
                                 same=int((change==0).sum()),largest_increase=float(change[worst]),
                                 median_abs_change=float(np.median(np.abs(change))),
                                 participants=len(keep),participant_gain=float(gain[masks].sum()),
                                 rest_gain=float(gain[~masks].sum()),
                                 worst_id=worst+1,largest_decrease=float(-change[best]),best_id=best+1)
        retained[epoch] = dict(endpoints=cut,box=box,individual=individual)
    return retained


def rms(items):
    return {t:{f:sqrt(fsum(item[t][f]**2 for item in items)/len(items))
               for f in ("x","q")} for t in TAGS}


def costs(records,epoch):
    metadata = {}
    for tag in TAGS:
        data,_,_,report = records[epoch+"-"+tag]
        row = metadata[tag] = work(data)
        row["ratio"] = row["total"]/metadata["refresh"]["total"]
        if tag in ("both","refresh"):
            row.update(wall=report["wall_seconds"],cpu=report["user_seconds"]+report["system_seconds"],
                       peak_mib=report["peak_kib"]/1024)
        if tag=="both":
            cold,warm = list(csv.DictReader(data["crossings.csv"].splitlines()))
            row.update(inward=int(warm["inward"]),outward=int(warm["outward"]),
                       retained=len(warm["retained"].split("|")),
                       first_ms=int(cold["preparation_ns"])/1.e6,
                       second_ms=int(warm["preparation_ns"])/1.e6)
    return metadata


def summarize(archive,records,selection):
    old = json.loads(gzip.decompress((HERE.parent/"approaches/endpoints.json.gz").read_bytes()))
    result = dict(epochs={}, largest_drift=max(r["momentum_error"] for _,_,_,r in records.values()))
    combined = {k:[] for k in MODES}
    require(set(archive)==set(selection["epochs"]),"epochs")
    for epoch,group in archive.items():
        end = group["endpoints"]
        for field in ("box","endpoints"):
            require(old[epoch][field].items() <= group[field].items(),"original reductions")
        keep = []
        cohorts = {k:[] for k in MODES}
        for p in selection["epochs"][epoch]["pairs"]:
            scores = rms([{t:separation(end[t][str(i)],end["finest"][str(i)]) for t in TAGS}
                          for i in (p["first"],p["second"])])
            keep.append(dict(p,scores=describe(scores)))
            if p["choice"]=="selected":
                combined[p["direction"]].append(scores)
                cohorts[p["direction"]].append(scores)
        for metric in group["individual"].values():
            require(sum(metric[f] for f in ("improved","worse","same"))==SIZE,"particle count")
        result["epochs"][epoch] = dict(pairs=keep, box=describe(group["box"]),
            individual=group["individual"], work=costs(records,epoch),
            selected={k:describe(rms(rows)) for k,rows in cohorts.items()})
    result["combined"] = {}
    for k,rows in combined.items():
        counts = {f:dict(better=sum(s["both"][f]<s["refresh"][f] for s in rows),
                         worse=sum(s["both"][f]>s["refresh"][f] for s in rows),
                         same=sum(s["both"][f]==s["refresh"][f] for s in rows)) for f in ("x","q")}
        result["combined"][k] = dict(pairs=len(rows),counts=counts,values=describe(rms(rows)))
    return result


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--native",nargs=2,type=Path,metavar=("ONE_WAY","COMBINED"))
    mode.add_argument("--table",action="store_true")
    args = cli.parse_args()
    records,selection = cases()
    if args.native:
        print(json.dumps(retain(*args.native,records,selection),sort_keys=True,allow_nan=False))
    else:
        archive = json.loads(gzip.decompress((HERE/"endpoints.json.gz").read_bytes()))
        result = summarize(archive,records,selection)
        if args.table:
            table(result)
        else:
            print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))
