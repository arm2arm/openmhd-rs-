"""One dependent REANA reduction of the MPI.md measurements, using physical rows."""
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import sys

N = 16**3


def digest(b):
    return sha256(b).hexdigest()


def read(path, tag):
    raw = Path(path).read_bytes()
    if digest(raw) != tag:
        raise ValueError(f"{path} differs")
    return raw


def check(a, b):
    if len(a) != len(b) or not a:
        raise ValueError("unmatched values")
    worst = max(abs(x-y)/max(1., abs(y)) for x, y in zip(a,b))
    if not all(map(math.isfinite, a)) or not all(map(math.isfinite,b)):
        raise ValueError("invalid number")
    return dict(maximum=worst, identical=a==b)


def rows(a,b):
    if len(a) != 8*(6+23*N+3*N+9+4*N) or len(a) != len(b):
        raise ValueError("physical layout")
    start = 0
    checks = {}
    for key,count in (("clock",6),("gas",16*N),("dark",7*N),("field",3*N),
                       ("ledger",9),("potential",3*N),("heat",N)):
        x, y = (struct.unpack_from(f"<{count}d", raw, start) for raw in (a,b))
        checks[key] = check(x,y)
        checks[key]["bits"]=a[start:start+8*count]==b[start:start+8*count]
        if key=="gas":
            def totals(s):
                cols = [3,4,5,6,7,10]
                return [math.fsum(s[j::16]) for j in cols]
            checks["mass_momentum_energy_owed"] = check(totals(x),totals(y))
        start += count*8
    return checks


def compare(plan):
    cases = plan["cases"]
    wanted={name+"-"+suffix for name in ("seed","zero") for suffix in ("reference","1","2","3")}
    wanted.update(("from-2-to-3","from-3-to-2"))
    wanted.update("invalid-"+k for k in ("damage","swap","motion","clock","seed"))
    if set(cases) != wanted:
        raise ValueError("case inventory")
    records, data = {}, {}
    for name,evidence in cases.items():
        record=json.loads(read(name+".json",evidence["result"]))
        config=record["plan"]
        if not record["passed"] or config["source"]!=plan["revision"] or config["binary"]["raw"]!=plan["binary"]:
            raise ValueError("input identity")
        if config["case"] != name or record["plan_sha256"]!=evidence["plan"]:
            raise ValueError("workflow plan")
        if name.startswith("invalid-"):
            if record["rejected"]!=name[8:] or not record["calls"][-1]["rejection"]:
                raise ValueError("failed rejection")
        else:
            if record["steps"] != 2 or record["linear"]!=0 or record["min_thermal"] <= 0:
                raise ValueError("missing step, failed fit or nonpositive cell")
            data[name]=read(name+".bin",record["physical"])
        records[name]=record
    results={}
    for name,actual in data.items():
        if name.endswith("reference"):
            continue
        reference="zero-reference" if name.startswith("zero") else "seed-reference"
        pairs=rows(actual,data[reference])
        histories=[records[label]["history"] for label in (name,reference)]
        # The wall-time stop does not create an extra output epoch.
        pairs["history"]=check(*[sum(h,[]) for h in histories])
        pairs["same_clock"]=records[name]["steps"]==records[reference]["steps"]
        pairs["pass"]=pairs["same_clock"] and all(r["maximum"]<=1e-11
                for r in pairs.values() if isinstance(r,dict))
        if name.startswith("from-"):
            direct="seed-"+name[-1]
            pairs["continuation_bits"]=actual==data[direct]
        results[name]=pairs
    return dict(revision=plan["revision"],binary=plan["binary"],comparisons=results,
                guards=sorted(r["rejected"] for r in records.values() if "rejected" in r),
                passed=all(v["pass"] for v in results.values()))


if __name__=="__main__":
    manifest=json.loads(read("cases.json",sys.argv[1]))
    read("compare.py",sys.argv[2])
    report=compare(manifest)
    report.update(manifest=sys.argv[1],code=sys.argv[2])
    data=(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n").encode()
    Path("comparison.json").write_bytes(data)
    print("RESULT",digest(data),report["passed"])
