"""Reproduce the owner limiter comparison with just the standard library."""
from collections import defaultdict
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"restart"))
import replay
from allocation import require, sha
from geometry.run import work

SOURCE = "5346de5f921d3c2eca535894ae8d3ccb924c44e6"
DATA = replay.ROOT/"tests/reference/m3_owner_slopes"/SOURCE[:10]
PRIOR = replay.ROOT/"tests/reference/m3_operator_faces/aaa5acdf40/mpich.zip"
ARCHIVE = "dce782af66b3a4fa7334491527bb93e82630b4c82786bda545a70a0570b52e66"
BASE_HASH = "035952c1359b04624ba4c7ba0208547e173643b1f1b93bc22059e9f972f6f0a9"


def configurations():
    yield "fault4", "fault", 4, 4, 1
    for side in (4, 8):
        yield f"serial{side}", "serial", side, 1, 1
        yield f"prefix{side}", "prefix", side, 2, 1
        for ranks in ((4, 8) if side == 8 else (4,)):
            for mode in ("control", "restart"):
                name = f"{mode}{side}" + ("r8" if ranks == 8 else "")
                yield name, mode, side, ranks, 8//ranks


def inventory(rows, side, owner, start, steps):
    """Match the collective operator and halo inventories at each clock."""
    n = side**3
    ticks = list(range(1, steps+1))
    openings = [t for t in ticks if t+start in (5, 9, 13)]
    sums = defaultdict(lambda: [0]*4)
    fits = [0]*steps
    controls = []
    motion = [0]*6
    for rank, record in enumerate(rows):
        log = record["diagnostics"]

        def series(tag, expected):
            data = [v.split() for v in log if v.startswith(tag+" ")]
            require([(int(v[1]), int(v[2])) for v in data] == [(rank,t) for t in expected],
                    tag+" rank or step")
            return [tuple(map(int, v[3:])) for v in data]

        fit = series("FITS", ticks)
        linear = series("LINEAR", ticks)
        setup = series("ADJACENCY", ticks)
        for k, ((local, count), (cut, pairs), (kept, edges, slots, width, restored)) in enumerate(
                zip(fit, linear, setup)):
            require(local == cut == 1 and 0 <= pairs <= kept <= count <= n, "fit coverage")
            require(restored == 0 and slots == edges and width > 0, "incidence recovery")
            if owner:
                require(count == kept, "second ring retained")
            fits[k] += count
        opened = series("OPENADJ", openings)
        reused = series("REUSEFITS", openings if owner else [])
        require(reused == ([(adj[0],) for adj in opened] if owner else []),
                "reused fit coverage")
        moments = series("MOMENTS", ticks)
        refresh = series("REOPEN", openings)
        controls.append((linear, setup, opened, moments, refresh))
        drift = series("SAMPLES", ticks if owner else [])
        restart = series("OPENSAMPLES", openings if owner else [])
        if owner:
            require(restart == [drift[t-2] for t in openings], "refreshed sample coverage")
            for row, face_row in zip(drift + restart, moments + refresh):
                faces, sides, prepared, uses, built, peak = row
                require(faces == face_row[0] and 0 <= faces <= face_row[-1] and
                        sides == 2*faces, "incident rate faces")
                require(0 <= prepared <= sides and prepared <= n*((faces+127)//128)
                        and 0 <= peak <= built <= uses and uses >= 10*sides and
                        10*prepared <= built and (not sides or peak > 0), "sample work")
                for i in range(5):
                    motion[i] += row[i]
                motion[5] = max(motion[5], peak)
        for tag, expected in (("OPFACES",ticks), ("OPENFACES",openings)):
            for faces, slots, width, shared, used in series(tag, expected):
                require(faces > n and slots == used == 0 and width > 0 and shared == 1,
                        "shared metric storage")
        for tag, expected in (("LIMITED",ticks), ("OPENLIMITED",openings)):
            for t, counts in zip(expected, series(tag, expected if owner else [])):
                own, donors, sent, got = counts
                require(min(counts) >= 0 and own+got == donors <= n, "limiter coverage")
                if tag == "LIMITED":
                    require(own <= linear[t-1][1] and donors <= fit[t-1][1], "limiter inputs")
                for j,v in enumerate(counts):
                    sums[tag,t][j] += v
        for _, owned, _, _, _, raw, limited in series(
                "INPUTS", [t for t in ticks if (t+start)%4 == 0 or t in openings]):
            require(owned <= limited <= raw <= n, "limiter support")
            if owner:
                require(raw == limited, "nonlocal slope dependency")
    for own, donors, sent, got in sums.values():
        require(own == n and donors == n+got and sent == got > 0, "global limiter delivery")
    sent = [sums["LIMITED",t][3] for t in ticks] if owner else []
    return fits, controls, sent, motion


def costs(rows, side, pending):
    timers, parents = [], []
    for row in rows:
        def lines(tag):
            return [v for v in row["diagnostics"] if v.startswith(tag+" ")]
        parents.append({"parent":lines("PARENT")})
        cost = lines("COST")
        require(len(cost)==1, "cost rows")
        timers.append({"cost":cost[0], "timing":lines("RESTART")})
    work(parents,side,"audit")
    result = replay.timings(timers,len(rows)-1,pending)
    result["advance"] = max(float(r["cost"].split()[2]) for r in timers)
    require(math.isfinite(result["advance"]), "advance timer")
    return result


def compare(doc, native):
    cases = doc["cases"]
    keys = {k for k,*_ in configurations()}
    require(set(cases) == set(doc["workflows"]) == keys, "case inventory")
    require(len(set(doc["workflows"].values())) == len(keys), "independent allocations")
    require(set(native) == keys-{"fault4"}, "native inventory")
    require(sha(PRIOR.read_bytes()) == BASE_HASH, "baseline hash")
    previous, images = replay.load(PRIOR,"reana.json")
    runner = sha((HERE/"case.py").read_bytes())
    for name, mode, side, ranks, workers in configurations():
        item = cases[name]
        spec = item["case"]
        require((spec["side"],spec["mode"],spec["ranks"],spec["workers"]) ==
                (side,mode,ranks,workers) and not spec["wave"], "case layout")
        require(spec["source"] == SOURCE and spec["runner"] == runner, "solver or driver")
        if mode == "fault":
            require(spec["binary"] == doc["fault"] and len(item["faults"]) == ranks, "fault build")
            for i, rows in enumerate(item["faults"]):
                require(len(rows) == len(set(rows)) == 13 and
                        f"SLOPEFAULTS {i} finite missing close opening rollback retry" in rows and
                        f"CURLFAULTS {i} column motion raw rollback retry" in rows and
                        f"TENSORFAULTS {i} finite missing rollback retry common flux" in rows and
                        f"INPUTFAULTS {i} vector scalar close opening rollback retry" in rows,
                        "collective failure and retry")
            continue
        require(spec["binary"] == doc["binary"] and len(item["ranks"]) == ranks, "MPI build")
        require(sha(native[name]) == item["checkpoint"], "stored bytes")
    result = {}
    for n in (4,8):
        prefix, serial = f"prefix{n}", f"serial{n}"
        ref = replay.check_files(native,cases,doc["binary"],n,prefix)
        replay.history(cases[serial]["ranks"],ref,0)
        replay.history(cases[prefix]["ranks"],ref[:2],0)
        old = replay.serial_rows(previous["cases"][serial],n)
        require([v[:-1] for v in ref] == [v[:-1] for v in old], "baseline diagnostics")
        for key in (prefix,serial):
            replay.compare(images[key],native[key],previous["binary"],doc["binary"])
        inventory(cases[prefix]["ranks"],n,True,0,2)
        for r in ((4,8) if n==8 else (4,)):
            comparison = []
            for mode in ("control","restart"):
                name = f"{mode}{n}" + ("r8" if r==8 else "")
                case = cases[name]
                rows = case["ranks"]
                require(case["case"]["parent"] == ref[1][-1], "pending input")
                require(native[name] == native[serial], "final byte comparison")
                replay.history(rows,ref[2:],2)
                counts, control, sent, work_counts = inventory(rows,n,mode=="restart",2,14)
                comparison.append((control,counts))
                result[name] = dict(costs(rows,n,native[prefix]),fits=sum(counts),remote=sum(sent),
                                    motion=work_counts,
                                    reused=sum(adj[0] for _,_,o,_,_ in control for adj in o) if sent else 0)
            (a,f), (b,g) = comparison
            require(a == b, "gas and connectivity work changed")
            require(result[name]["motion"][4] < result[name]["motion"][3], "no sample reduction")
            require(all(x >= y for x,y in zip(f,g)), "extra quadratic fits")
    return result


def timing(doc, rows, driver):
    from statistics import median
    from pair import fingerprint

    require(len(rows) == 8, "timing pair count")
    ids = list(doc["workflows"].values()) + [r["workflow"] for r in rows]
    require(len(ids) == len(set(ids)), "independent timing pairs")
    pairs = []
    for index, row in enumerate(rows):
        ranks, number = (4 if index < 4 else 8), index % 4 + 1
        key = "8r8" if ranks == 8 else "8"
        job = row["job"]
        require(job["pair"] == number and job["driver"] == driver and
                job["case"] == doc["cases"]["restart"+key]["case"], "timing configuration")
        serial = doc["cases"]["serial8"]["checkpoint"]
        order = ["control", "restart"]
        if number in (2,3):
            order.reverse()
        require([r["mode"] for r in row["results"]] == order, "timing order")
        values = {}
        for attempt in row["results"]:
            mode = attempt["mode"]
            reference = doc["cases"][mode+key]["ranks"]
            require(attempt["checkpoint"] == serial == job["serial"] and
                    attempt["stamp"] == job["science"][mode] == fingerprint(reference),
                    "timing diagnostics")
            cost = [line.split() for line in attempt["cost"]]
            require([(v[0], int(v[1])) for v in cost] == [("COST",i) for i in range(ranks)]
                    and all(len(v) == 6 and math.isfinite(float(v[2])) and float(v[2]) > 0
                            and int(v[3]) > 0 for v in cost), "timing coverage")
            values[mode] = max(float(v[2]) for v in cost)
        pairs.append((ranks,order[0],values["control"],values["restart"]))
    yield "| MPI × threads | First mode | Control (s) | Owner (s) | Owner time change |"
    yield "| --- | --- | ---: | ---: | ---: |"
    for ranks in (4,8):
        items = [r for r in pairs if r[0] == ranks]
        items.append((ranks,"median",median(r[2] for r in items),median(r[3] for r in items)))
        for _, name, a, b in items:
            first = "owner" if name == "restart" else name
            yield f"| {ranks} × {8//ranks} | {first} | {a:.3f} | {b:.3f} | {100*(b/a-1):+.1f}% |"


def paired_table():
    import json
    raw = (DATA/"pairs.json").read_bytes()
    require(sha(raw) == "fbf07c6d58e6e4408e3aeb0b98a857613af70dea204476eaf90ea2f4984aa3a2", "pair digest")
    doc, _ = replay.load(DATA/"mpich.zip","reana.json")
    return timing(doc, json.loads(raw), sha((HERE/"pair.py").read_bytes()))


def verify():
    path = DATA/"mpich.zip"
    require(sha(path.read_bytes()) == ARCHIVE, "archive hash")
    return compare(*replay.load(path,"reana.json"))


def tables(result):
    yield "| Cells | MPI × threads | Drift fits before | Drift fits after | Reduction | Fits reused on opening | Remote slopes | Advance (s) | Received (MiB) | Peak (MiB) |"
    yield "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    for side,ranks in ((4,4),(8,4),(8,8)):
        key = str(side)+("r8" if ranks==8 else "")
        a,b = result["control"+key],result["restart"+key]
        reduction = 100*(1-b["fits"]/a["fits"])
        def pair(k,scale=1):
            return " → ".join(f"{r[k]/scale:.3f}" for r in (a,b))
        yield (f"| {side}³ | {ranks} × {8//ranks} | {a['fits']:,} | {b['fits']:,} | "
               f"{reduction:.1f}% | {b['reused']:,} | {b['remote']:,} | {pair('advance')} | {pair('traffic',2**20)} | {pair('peak')} |")

    yield ""
    yield "| Cells | MPI × threads | Face sides | Prepared fits | Sample uses | Samples prepared | Reduction | Peak live samples per rank |"
    yield "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"
    for side, ranks in ((4,4),(8,4),(8,8)):
        key = str(side)+("r8" if ranks==8 else "")
        _, sides, fits, uses, built, peak = result["restart"+key]["motion"]
        yield (f"| {side}³ | {ranks} × {8//ranks} | {sides:,} | {fits:,} | {uses:,} | "
               f"{built:,} | {100*(1-built/uses):.1f}% | {peak:,} |")


if __name__ == "__main__":
    print(*tables(verify()),sep="\n")
    print(*paired_table(),sep="\n")
