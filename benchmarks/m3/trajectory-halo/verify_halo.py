"""Replay the solver, per-owner proof work and distributed trajectory records."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"swept-cover"))
import verify_cover as cover
from allocation import require, sha

slopes, replay = cover.slopes, cover.replay
SOURCE = "7ddb26ba785531965d4789feb758f50be80bec04"
DATA = replay.ROOT/"tests/reference/m3_trajectory_halo"/SOURCE[:10]
ARCHIVE = "1cfbb8d086f89c18c8b797cf49043191b94438aed73319e349ca71ec384cd1d9"
PATCHES = "60c6f6c1788061c0bcd05b17bb3eba92b80a4ae48d72ccbb10064ae5faba83be"
BINARY = "18cf13e353ef59c5f94c2d718cc427ca02d3372e129ecd13dce58a399df59f7d"


def lines(record, tag):
    return [s.split() for s in record["diagnostics"] if s.startswith(tag+" ")]


def retained(rows, side, prefix, enabled):
    steps = 2 if prefix else 14
    openings = {1} if prefix else {3,7,11}
    peak = 0
    for rank, record in enumerate(rows):
        patches = lines(record, "PATHHALO")
        require([(int(p[1]), int(p[2])) for p in patches] ==
                ([(rank,i+1) for i in range(steps)] if enabled else []), "PATHHALO coverage")
        for i, (p,w) in enumerate(zip(patches, lines(record, "WINDOW")), 1):
            total, local = map(int, p[3:])
            owned = int(w[4])
            require(total == (side**3 if i in openings else 0) and
                    0 <= owned <= local <= total and bool(local) == bool(owned),
                    "trajectory population")
            peak = max(peak, local)
    return peak


def compare(doc, native):
    cases = doc["cases"]
    keys = {k for k,*_ in slopes.configurations()}
    require(set(cases) == set(doc["workflows"]) == keys and set(native) == keys-{"fault4"},
            "registered layouts")
    require(len(set(doc["workflows"].values())) == len(keys), "unique allocation")
    prior = cover.DATA/"mpich.zip"
    require(sha(prior.read_bytes()) == cover.ARCHIVE, "previous archive")
    previous, images = replay.load(prior, "reana.json")
    driver = sha((HERE/"case.py").read_bytes())
    for name, mode, n, ranks, workers in slopes.configurations():
        item = cases[name]
        spec = item["case"]
        require((spec["side"], spec["mode"], spec["ranks"], spec["workers"]) ==
                (n,mode,ranks,workers) and not spec["wave"], "case layout")
        require(spec["source"] == SOURCE and spec["runner"] == driver, "input build")
        if mode == "fault":
            require(spec["binary"] == doc["fault"] and
                    item["faults"] == previous["cases"]["fault4"]["faults"], "rollback")
            continue
        require(spec["binary"] == doc["binary"] and len(item["ranks"]) == ranks, "solver")
        require(sha(native[name]) == item["checkpoint"], "stored bytes")
    result = []
    for n in (4,8):
        prefix, serial = f"prefix{n}", f"serial{n}"
        ref = replay.check_files(native, cases, doc["binary"], n, prefix)
        replay.history(cases[serial]["ranks"], ref, 0)
        replay.history(cases[prefix]["ranks"], ref[:2], 0)
        old = replay.serial_rows(previous["cases"][serial], n)
        require([v[:-1] for v in ref] == [v[:-1] for v in old], "physical baseline")
        for key in (prefix, serial):
            replay.compare(images[key], native[key], previous["binary"], doc["binary"])
        rows = cases[prefix]["ranks"]
        slopes.inventory(rows, n, True, 0, 2)
        cover.inventory(rows, n, True, True)
        retained(rows, n, True, True)
        for r in ((4,8) if n == 8 else (4,)):
            pairs = []
            key = str(n)+("r8" if r==8 else "")
            for mode in ("control", "restart"):
                name = mode+key
                case = cases[name]
                rows = case["ranks"]
                require(case["case"]["parent"] == ref[1][-1], "pending input")
                require(native[name] == native[serial], "serial byte comparison")
                replay.history(rows, ref[2:], 2)
                magnetic = slopes.inventory(rows, n, True, 2, 14)
                routes, checks, before, after, proof = cover.inventory(rows, n, False, True)
                peak = retained(rows, n, False, mode=="restart")
                counts = [lines(row, "PATHSITES") for row in rows]
                cost = slopes.costs(rows, n, native[prefix])
                pairs.append((magnetic, routes, checks, counts, cost["traffic"], proof, cost["advance"]))
            control, patch = pairs
            require(control[:4] == patch[:4], "owner work or search visits changed")
            result.append((n,r,checks,before,after,peak,control[4:],patch[4:]))
    return result


def spatial(cases, used):
    layouts = {("idle",8,4,1), ("irregular",8,8,1), ("irregular",16,4,2),
               ("irregular",16,8,1), ("irregular",32,8,1)}
    runner = sha((HERE/"patch.py").read_bytes())
    totals = {}
    seen = set(used)
    result = []
    for case in cases:
        spec = case["case"]
        key = tuple(spec[k] for k in ("kind","side","ranks","workers"))
        require(key in layouts and spec["binary"] == BINARY and spec["runner"] == runner
                and spec["source"] == SOURCE, "spatial build or layout")
        layouts.remove(key)
        require(len(case["workflow"]) == 64 and case["workflow"] not in seen,
                "spatial allocation")
        seen.add(case["workflow"])
        kind,n,r,t = key
        rows = case["ranks"]
        require([v["rank"] for v in rows] == list(range(r)), "spatial ranks")
        owned = [v["owned"] for v in rows]
        expect = [1,511,0,0] if kind == "idle" else [n**3//r]*r
        require(owned == expect, "spatial ownership")
        for row in rows:
            require(all(type(x) is int and x>=0 for x in row.values()), "invalid spatial record")
            local, count = row["local"], row["owned"]
            require(row["events"] <= count <= local <= n**3 and
                    count <= row["tight"] <= row["broad"] <= count*n**3 and
                    bool(count) == bool(local) and row["ns"] > 0, "invalid spatial counts")
        events,broad,tight,traffic = [sum(v[k] for v in rows)
                                       for k in ("events","broad","tight","received")]
        require(totals.setdefault(n, (events,broad,tight)) == (events,broad,tight),
                "partition changed event or candidate counts")
        result.append((n,kind,r,t,max(v["local"] for v in rows),events,broad,tight,traffic))
    require(not layouts, "missing spatial comparison")
    return sorted(result)


def verify():
    path = DATA/"mpich.zip"
    raw = (DATA/"patches.json").read_bytes()
    require(sha(path.read_bytes()) == ARCHIVE and sha(raw) == PATCHES, "archive digest")
    doc, native = replay.load(path, "reana.json")
    return compare(doc,native), spatial(json.loads(raw),doc["workflows"].values())


def tables(solver, spatial_rows):
    yield "| Cells | Cut | MPI × threads | Peak sites per rank | Retained | Events | Broad sites | Tight sites | Bytes received |"
    yield "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    for n,kind,r,t,local,events,broad,tight,traffic in spatial_rows:
        cut = "Uneven" if kind=="idle" else "Peano–Hilbert"
        yield (f"| {n}³ | {cut} | {r} × {t} | {local:,} | {100*local/n**3:.2f}% | "
               f"{events:,} | {broad:,} | {tight:,} | {traffic:,} |")
    yield ""
    yield "## Coupled restarts"
    yield ""
    yield "| Cells | MPI × threads | Proofs | Peak sites per rank | Received (MiB) | Proof time (s) | Advance time (s) |"
    yield "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"
    for n,r,checks,_,_,peak,a,b in solver:
        yield (f"| {n}³ | {r} × {8//r} | {checks:,} | {peak:,} | "
               f"{a[0]/2**20:.3f} → {b[0]/2**20:.3f} | {a[1]:.3f} → {b[1]:.3f} | "
               f"{a[2]:.3f} → {b[2]:.3f} |")


if __name__ == "__main__":
    print("\n".join(tables(*verify())))
