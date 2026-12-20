"""Verify the FFT counts and communication tests independently of Slurm."""
import argparse
import json
from pathlib import Path
import math
import re
from statistics import median


def require(ok, label):
    if not ok:
        raise ValueError(label)


def tokens(line):
    return dict(word.split("=", 1) for word in line.split())


def ownership(row):
    ranks, threads = row["ranks"], row["threads"]
    records = row["records"]
    require(len(records)==ranks and ranks >= row["nodes"] > 0 and threads > 0, "layout")
    require(row["wall"]>0 and math.isfinite(row["wall"]) and row["job"]>0, "cost")
    require(re.fullmatch("[a-f0-9]{64}", row["digest"]), "executable")
    cores, memory = set(), []
    for lines in records:
        bind, = [s for s in lines if s.startswith("BIND ")]
        peak, = [s for s in lines if s.startswith("PEAK ")]
        node, *cpus = map(int, bind.split()[1:])
        require(0 <= node < row["nodes"] and len(cpus)==threads, "affinity")
        for cpu in cpus:
            require(cpu>=0 and (node,cpu) not in cores, "oversubscription")
            cores.add((node,cpu))
        memory.append(int(peak.split()[1]))
    require(len({k[0] for k in cores})==row["nodes"] and min(memory)>0, "placement")
    return max(memory)


def check_small(row):
    peak = ownership(row)
    require(row["exe"]=="pm-slabs" and not row["fields"] and row["args"]==[str(row["threads"])], "small command")
    check_matches(row["stdout"], row["ranks"], row["threads"])
    return peak


def check_matches(lines, p, threads):
    require(lines[-1]==f"PASS {p} {threads}", "solver verdict")
    require([s for s in lines if s.startswith("REJECT ")]==(["REJECT 2 8 8"] if p>1 else []), "fault coverage")
    expected = {(law,n):29 for law,n in (("cic",5),("cic",8),("gaussian",31),("tsc",32))}
    expected.update({(law,n):k for n in (5,8) for law,k in
                     (("volume",11),("compensated",11),("interlaced",11),("gas-only",8))})
    require(len(lines)==len(expected)+1+int(p>1),"small inventory")
    for line in lines:
        if not line.startswith("MATCH "):
            continue
        _, law, *fields = line.split()
        n, count, ranks, sources, z, y, x, samples, transforms = map(int,fields)
        require(expected.pop((law,n),None)==count and ranks==p, "case")
        planes = math.ceil(n/p)
        spectral = planes
        if law=="interlaced":
            groups=n//2+1
            owned=[0]*p
            for i in range(groups):
                owner=next(k for k in range(p) if i<(k+1)*(groups//p)+min(k+1,groups%p))
                owned[owner]+=1 if i==0 or 2*i==n else 2
            spectral=max(owned)
        require(z==x==planes*n*n and y==spectral*n*n and transforms==12*n*n, "FFT counts")
        largest=math.ceil(count/p) if count==29 else math.ceil(8/p)+math.ceil((count-8)/p)
        require(0<samples<=n**3 and sources==largest,"source coverage")
    require(not expected, "missing comparison")


def trees(row, side, ranks):
    memory = ownership(row)
    p = side**3
    pm = 2*side
    require(row["ranks"]==ranks and row["nodes"]==min(2,ranks) and row["threads"]==1, "tree placement")
    require(row["exe"]=="treepm-mpi" and row["args"][0]==str(side), "static fixture")
    mode = row["args"][1]
    require(mode in ("distributed","slabs","reference","slab-paired"),"tree mode")
    require((mode=="reference")==(ranks==1),"reference layout")
    repeat = 8 if mode=="slab-paired" else 1
    require(row["args"][2:]==(["--repeat","8"] if repeat==8 else []),"repetitions")
    require(len(row["fields"])==len(row["stdout"])==repeat and len(set(row["fields"]))==1, "force hashes")
    require(re.fullmatch("[0-9a-f]{64}",row["fields"][0]),"field digest")
    stats = [tokens(s) for s in row["stdout"]]
    repeated = ("exact","pairs","groups")
    for d in stats:
        require([int(d[k]) for k in ("side","mesh","particles","ranks")]==[side,pm,p,ranks], "problem size")
        require(all(0 <= float(d[k]) < 1e-10 for k in ("momentum","closure")),"tree budget")
        require(all(d[k]==stats[0][k] for k in (*repeated,"input","energy")),"tree changed within run")
    steps = [1,2,4,7] if repeat==8 else [0] if mode=="slabs" else []
    peaks, sums, reports, timings = [], [], [], []
    for r,log in enumerate(row["records"]):
        def get(tag):
            return [tokens(s[len(tag)+1:]) for s in log if s.startswith(tag+" ")]
        tree, slabs, times = get("tree"), get("slab"), get("iteration")
        require(len(tree)==repeat and all(int(t["pairs"])>0 for t in tree),"idle or missing tree rank")
        require(all(int(t["rank"])==r for t in tree+slabs+times),"misrouted rank")
        require([int(s["index"]) for s in slabs]==steps,"PM scheduling")
        require([int(t["index"]) for t in times]==(list(range(8)) if repeat==8 else []),"iteration census")
        for t in times:
            require(0<float(t["total"]) and float(t["fft"])>=0 and t["overlap"]=="false","timing")
        for s in slabs:
            require(int(s["rows"])==p//ranks+int(r<p%ranks), "particle range")
            expect = (pm//ranks+int(r<pm%ranks))*pm*pm
            require(all(int(s[k])==expect for k in ("deposited","spectral","inverse")), "plane owner")
            require(int(s["lines"])==12*expect//pm and 0<int(s["samples"])<=pm**3 and int(s["received"])>0,
                    "slab work")
        reports.append(tree)
        peaks.append(slabs)
        timings.append(times)
    for i, d in enumerate(stats):
        for k in repeated:
            require(sum(int(log[i][k]) for log in reports)==int(d[k]), "tree interaction census")
    for i,_ in enumerate(steps):
        totals = {k:sum(int(log[i][k]) for log in peaks) for k in ("deposited","spectral","inverse","lines","rows","received")}
        require([totals[k] for k in ("deposited","spectral","inverse","lines","rows")]==[pm**3]*3+[12*pm*pm,p],
                "global FFT budget")
        sums.append(totals["received"])
    result = dict(peak_kib=memory, received=sums)
    if repeat==8:
        for name, slots in (("root", [0,3,5,6]), ("slab",steps)):
            result[name] = dict(fft=median(float(stats[i]["fft"]) for i in slots),
                                step=median(max(float(t[i]["total"]) for t in timings) for i in slots))
    return stats[0],result


def compare(reference, candidate, side):
    require(reference["digest"]==candidate["digest"], "changed executable")
    a, _ = trees(reference,side,1)
    b, report = trees(candidate,side,4)
    require(all(a[k]==b[k] for k in ("input","pairs","exact","groups")), "different catalogue or tree")
    err = abs(float(b["energy"])/float(a["energy"])-1)
    require(err<1e-10,"energy")
    return report,err


def reduce_fields(root, first, second, side):
    from array import array
    from hashlib import sha256
    import sys

    def field(row):
        folder = root/f"run-{row['job']}"
        for i, wanted in enumerate(row["fields"]):
            filename = f"field-{i}.bin" if i else "field.bin"
            raw = (folder/filename).read_bytes()
            require(len(raw)==56*side**3 and sha256(raw).hexdigest()==wanted,"native field")
        data = array("d")
        data.frombytes(raw)
        if sys.byteorder!="little":
            data.byteswap()
        require(all(map(math.isfinite,data)), "nonfinite")
        return data

    report,energy = compare(first,second,side)
    a,b = field(first),field(second)
    relative = {"energy":energy}
    for key, columns in (("short",(0,1,2)),("potential",(3,)),("total",(4,5,6))):
        num=math.fsum((a[i]-b[i])**2 for col in columns for i in range(col,len(a),7))
        denom=math.fsum(a[i]**2 for col in columns for i in range(col,len(a),7))
        relative[key]=math.sqrt(num/denom)
        require(relative[key]<1e-10,"relative "+key)
    return dict(side=side, relative=relative, paired=report, fields=[first["fields"][0],second["fields"][0]])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("side",type=int,choices=[16,64])
    parser.add_argument("jobs",nargs=2,type=int)
    args=parser.parse_args()
    pair=[json.loads(Path(f"run-{i}/record.json").read_bytes()) for i in args.jobs]
    require([r["job"] for r in pair]==args.jobs and pair[1]["args"][1]=="slab-paired","job identity")
    print(json.dumps(reduce_fields(Path.cwd(),*pair,args.side),sort_keys=True,allow_nan=False))
