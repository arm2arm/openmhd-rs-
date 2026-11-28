"""Compare the actual first Heun predictor and full step to refined RK4 on the same spatial ODE."""
import argparse
import gzip
import hashlib
import json
import math
import sys
import tarfile
from pathlib import Path

from review_m2c_smooth_step import END, cell_oracle, require

HEUN = {4:(8, 16, 32, 64, 128), 6:(16, 32, 64, 128, 256)}
RK4 = (512, 1024, 2048)
TAGS = ("INITIAL", "PREDICTOR", "REFERENCE", "FINAL")
REQUIRED = ("state", "potential", "field")
FLOOR = 256 * sys.float_info.epsilon


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load_records(archive, field, n, endpoint_control=False):
    """Validate case/command, unique UUID, outputs, stdout part and catalog links."""
    with tarfile.open(archive, "r:gz") as ar:
        require(all(m.isfile() for m in ar.getmembers()), "regular packet members")
        plan = json.load(ar.extractfile("plan.json"))
        schema = "m2c-finite-endpoint-control-v1" if endpoint_control else "m2c-temporal-v1"
        require(plan["schema"] == schema and plan["field"] == field
                and plan["planes"] == n, "registered measurement")
        catalog = (("endpoint-v1",HEUN[n]),("heun",HEUN[n][:1]),("rk4",RK4[:1])) if endpoint_control else (
            ("heun",HEUN[n]),("rk4",RK4))
        tags = {f"{method}-{steps}" for method, levels in catalog
                for steps in levels}
        require(set(plan["cases"]) == tags, "exact temporal catalog")
        names = {"native.json", "terminal.json", "service.json", "stdout.gz", "stderr.txt"}
        expected = {"plan.json"} | {k+"/"+name for k in tags for name in names}
        require(set(ar.getnames()) == expected and len(ar.getnames()) == len(expected), "packet inventory")
        rows, seen = {}, set()
        for mode, levels in catalog:
            for steps in levels:
                key = f"{mode}-{steps}"
                data = {name: ar.extractfile(key+"/"+name).read() for name in names}
                require({k: sha(v) for k, v in data.items()} == plan["cases"][key]["hashes"], key+" hashes")
                native, term, service = (json.loads(data[name+".json"]) for name in ("native", "terminal", "service"))
                uid = term["id"]
                require(uid == service["uuid"] == plan["cases"][key]["uuid"] and uid not in seen
                        and term["status"] == "finished" and term["version"] == 1, key+" original workflow")
                seen.add(uid)
                args = [field, "deforming", str(steps), "0", str(n), "2", "--temporal", mode]
                case = native["case"]
                require(case["program"] == "m2c-smooth-step" and case["args"] == args
                        and case["binary"] == plan["binary"] and case["source"] == plan["source"]
                        and case["build"] == plan["build"] and case["protocol"] == plan["protocol"]
                        and not native["timed_out"] and native["returncode"] == 0, key+" native command")
                require(service["outputs"]["result.json"]["sha256"] == sha(data["native.json"])
                        and service["outputs"]["stderr.txt"]["sha256"] == sha(data["stderr.txt"])
                        == native["stderr_sha256"], key+" original downloads")
                zipped = data["stdout.gz"]
                expected_parts = {f"stdout.part{i:04d}": {"sha256": sha(zipped[j:j+700000]),
                                  "bytes": len(zipped[j:j+700000])}
                                  for i, j in enumerate(range(0, len(zipped), 700000))}
                require(expected_parts and native["parts"] == expected_parts, key+" stdout part hashes")
                raw = gzip.decompress(zipped)
                require(sha(raw) == native["stdout_sha256"] and len(raw) == native["native_stdout_bytes"],
                        key+" unmodified stdout")
                states = parse(raw, mode, steps, n, args[:6], native["counts"])
                rows[mode, steps] = (states, uid)
    return plan, rows


def parse(raw, mode, steps, n, args, expected_counts):
    data, gauges, stages, counts = {}, {}, [], {}
    for line in raw.splitlines():
        word, *tokens = line.decode("ascii").split()
        vals = list(map(float, tokens))
        require(all(map(math.isfinite, vals)), "nonfinite time record")
        counts[word] = counts.get(word, 0) + 1
        if word in TAGS:
            require(len(vals) == 18 and vals[1].is_integer(), "cell shape and integer ID")
            owner = int(vals[1])
            rows = data.setdefault((word, vals[0]), {})
            require(0 <= owner < n**3 and owner not in rows, "unique cell identity")
            rows[owner] = vals[2:]
        elif word.endswith("_GAUGE") and word[:-6] in TAGS:
            key = word[:-6], vals[0]
            require(len(vals) == 10 and key not in gauges and all(x.is_integer() for x in vals[7:]),
                    "gauge shape, winding and uniqueness")
            require(all(0 <= p < 1 for p in vals[4:7]), "wrapped origin")
            gauges[key] = vals[1:4] + [p+w for p,w in zip(vals[4:7],vals[7:])]
        else:
            required_tag = {"heun":"HEUN_STAGE", "rk4":"RK4_STAGE", "endpoint-v1":"ENDPOINT_STAGE"}[mode]
            require(word == required_tag, "unknown time series tag")
            stages.append(vals)
    require(counts == expected_counts, "stdout row counts")
    expected_times = {("INITIAL", 0.), ("FINAL", END)}
    if mode in ("heun","endpoint-v1"):
        expected_times.add(("PREDICTOR", END/steps))
        require(len(stages) == 2*steps, "two Heun stages per step")
        for i, row in enumerate(stages):
            j, side = i//2 + 1, i%2
            require(len(row) == 9 and row[:3] == [j, side, j*END/steps] and row[3] >= END/steps
                    and 0 <= row[4] <= 1e-9 and row[5].is_integer() and row[5] > 0
                    and 0 <= row[6] <= 1e-12 and min(row[7:]) > 0, "accepted Heun closure")
    else:
        expected_times.update(("REFERENCE", END/j) for j in HEUN[n])
        require(len(stages) == steps, "four RK4 rates per step")
        for j, row in enumerate(stages, 1):
            require(len(row) == 7 and row[:2] == [j, j*END/steps] and row[2] >= END/steps
                    and all(0 <= q <= 1e-9 for q in row[3:]), "reference solve and timestep")
    require(set(data) == set(gauges) == expected_times, "sampled matching endpoints")
    ref_total = None
    for key in sorted(data, key=lambda k: k[1]):
        rows = data[key]
        require(set(rows) == set(range(n**3)), "complete persistent owner catalog")
        require(abs(math.fsum(r[0] for r in rows.values()) - 1) <= 1e-12, "domain volume")
        total = [math.fsum(r[k] for r in rows.values()) for k in range(4,9)]
        if ref_total is None:
            ref_total = total
        require(max(abs(q-p) for q,p in zip(total,ref_total)) <= 1e-10*max(1.,ref_total[4]),
                "periodic conserved budget")
        for k in range(13,16):
            require(abs(math.fsum(r[0]*r[k] for r in rows.values())) <= 0.05e-9, "periodic field mean")
        for owner,r in rows.items():
            target = cell_oracle(args, n, owner, key[1])
            require(r[0] > 0 and abs(r[0]/target["volume"]-1) <= 1e-12
                    and max(abs(a-b) for a,b in zip(r[1:4],target["position"])) <= 2e-13, "analytic cell chart")
            if key[1] == 0:
                require(max(abs(a-b) for a,b in zip(r[4:9], target["q"])) <= 5e-14
                        and max(abs(a-b) for a,b in zip(r[9:12], target["a"])) <= 5e-14
                        and r[12] == 0, "exact initialized helix")
            v=r[0]
            density = r[4]/v
            thermal = r[8]/v - sum((m/v)**2 for m in r[5:8])/(2*density) - sum(b*b for b in r[13:])/2
            require(density > 0 and thermal > 0, "positive recovered gas")
    return {k:(v,gauges[k]) for k,v in data.items()}


def distance(lhs, rhs, field):
    x, gx = lhs
    y, gy = rhs
    pscale = 0.05/(math.tau*math.sqrt(6 if field == "stationary" else 3))
    cs = math.sqrt(5/3)
    terms = {k: [] for k in ("gas", "potential", "cleaning", "field")}
    for i,r in x.items():
        s = y[i]
        v = s[0]
        require(abs(r[0]/v-1) <= 1e-12 and max(abs(a-b) for a,b in zip(r[1:4],s[1:4])) <= 2e-13,
                "compare the same moving control volume")
        for group, a, b, scales in (
            ("gas",r[4:9],s[4:9],[v,v*cs,v*cs,v*cs,v*cs*cs]),
            ("potential",r[9:12],s[9:12],[pscale]*3),
            ("cleaning",r[12:13],s[12:13],[pscale*cs]),
            ("field",r[13:],s[13:],[0.05]*3),
        ):
            terms[group].append(v*math.fsum(((p-q)/h)**2 for p,q,h in zip(a,b,scales)))
    squared = {k: math.fsum(v) for k,v in terms.items()}
    squared["gauge"] = math.fsum(((p-q)/pscale)**2 for p,q in zip(gx[:3],gy[:3]))
    squared["origin"] = math.fsum((p-q)**2 for p,q in zip(gx[3:],gy[3:]))
    squared["state"] = math.fsum(squared.values())
    return {k: math.sqrt(v) for k,v in squared.items()}


def order(errors):
    log = [math.log2(x) for x in errors]
    return -sum((i-2)*v for i,v in enumerate(log))/10


def measure(archive, field, n):
    plan, records = load_records(archive,field,n)
    initial = records["rk4",2048][0]["INITIAL",0.]
    require(all(states["INITIAL",0.] == initial for states,_ in records.values()),
            "identical initial discrete state, chart and gauge")
    summary = {}
    for stage in ("predictor", "final"):
        rows = []
        for steps in HEUN[n]:
            t = END/steps if stage == "predictor" else END
            tag = "REFERENCE" if stage == "predictor" else "FINAL"
            reference = [records["rk4",s][0][tag,t] for s in RK4]
            primary = records["heun",steps][0][stage.upper(),t]
            coarse = distance(reference[0],reference[1],field)
            fine = distance(reference[1],reference[2],field)
            error = distance(primary,reference[2],field)
            rows.append(dict(steps=steps,dt=END/steps,time=t,error=error,
                             rk512_to_1024=coarse,rk1024_to_2048=fine))
        gates = {}
        for k in REQUIRED:
            errors = [row["error"][k] for row in rows]
            floors = [max(FLOOR,4*row["rk1024_to_2048"][k]) for row in rows]
            resolved = all(e > 10*f for e,f in zip(errors,floors))
            reference_refines = all(row["rk1024_to_2048"][k] <= max(FLOOR,row["rk512_to_1024"][k]) for row in rows)
            slope = order(errors) if all(x > 0 for x in errors) else None
            gates[k] = dict(order=slope, floors=floors, above_floor=resolved,
                            reference_refines=reference_refines,
                            passed=resolved and reference_refines and slope is not None and slope >= 1.8
                                   and all(a>b for a,b in zip(errors, errors[1:])))
        summary[stage] = dict(rows=rows, gates=gates)
    return dict(schema="m2c-temporal-result-v1",field=field,planes=n,source=plan["source"],
                build=plan["build"],native_uuids={f"{m}-{s}":uid for (m,s),(_,uid) in records.items()},
                stages=summary,passed=all(g["passed"] for info in summary.values() for g in info["gates"].values()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet", type=Path)
    p.add_argument("field", choices=("advection","stationary"))
    p.add_argument("planes", type=int, choices=(4,6))
    p.add_argument("output", type=Path)
    a = p.parse_args()
    a.output.write_text(json.dumps(measure(a.packet,a.field,a.planes),sort_keys=True,indent=2,allow_nan=False)+"\n")
