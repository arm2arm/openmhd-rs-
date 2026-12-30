"""Summarize measured work and the sign of each matched change against η/64."""
import csv
import gzip
import json
import math
from check_tree import HERE, summarize, require


def inspect(summary):
    packed = json.loads(gzip.decompress((HERE/"residuals.json.gz").read_bytes()))
    scores = packed["scores"]
    with (HERE/"scores.tsv").open() as source:
        reader = csv.DictReader(source,delimiter="\t")
        seen = set()
        for row in reader:
            case = "/".join(row[k] for k in ("step","case","control"))
            name = row["sample"]
            item = scores[case][name]
            require((case,name) not in seen and item["n"]==int(row["N"]),"duplicate or wrong count")
            seen.add((case,name))
            for source,key in (("x_rms_Mpc_h","x_rms"),("x_max_Mpc_h","x_max"),
                               ("q_rms_km_s","q_rms"),("relative_velocity","v_relative")):
                require(math.isfinite(item[key]) and item[key]>=0
                        and row[source]==f"{item[key]:.10e}","score disagreement")
    require(len(seen)==sum(map(len,scores.values())),"score inventory")
    for step in (1,2):
        error = scores[f"{step}/open/direct"]["box"]
        require(error["x_rms"]/100<1e-10 and error["v_relative"]<1e-10,"open force bounds")
    print("case","scheduled","exact","groups","prep_ms","wall_s","cpu_s","peak_MiB",sep="\t")
    for name,run in summary["cases"].items():
        def count(field):
            seq = [m[field] for m in run["steps"]]
            return "-" if None in seq else sum(seq)
        timing = run["cost"]
        prep = f'{sum(run["preparation_ns"])/1e6:.3f}' if run["preparation_ns"] else "-"
        print(name,count("scheduled"),count("exact"),count("groups"),prep,
              *(f"{timing[k]:.3f}" for k in ("wall","cpu","peak_mib")),sep="\t")
    print()
    print("ordinary","delayed","sample","quantity","before","after","lower_pairs","higher_pairs",sep="\t")
    for before,after in (("plain","direct"),("plainquad","quad")):
        a,b = [scores[f"2/{k}/finest"] for k in (before,after)]
        for group in ("box","inward","outward","traced","target","neighbour"):
            pairs = [k for k in a if k.startswith(group+"_")]
            for key in ("x_rms","q_rms"):
                minus = sum(b[p][key]<a[p][key] for p in pairs)
                plus = sum(b[p][key]>a[p][key] for p in pairs)
                print(before,after,group,key,f"{a[group][key]:.10e}",f"{b[group][key]:.10e}",
                      minus if pairs else "-",plus if pairs else "-",sep="\t")


if __name__=="__main__":
    inspect(summarize())
