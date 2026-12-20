"""Verify the stored clock decisions, control payload and native continuations."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"trajectory-halo"))
import verify_halo as halo
from allocation import require, sha

slopes, replay = halo.slopes, halo.replay
SOURCE = "ad6bcc2e102c8fa9d91705d5cc9a869eb81598ff"
DATA = replay.ROOT/"tests/reference/m3_clock_caps"/SOURCE[:10]
ARCHIVE = "3dfdb51d93337c7851a26d53c5e0474d4d4d3a1f82acccc3bdab25f4eaed3d62"
BINARY = "d2b1c2790634d32d5ed5a2b41a92642903276598adb33b69b9b110ea41038535"
FINAL = "6f3bf854ec8c5282303bb418a36f4fc0e0091f71"
OTHER = DATA.parent/FINAL[:10]
SECOND_ARCHIVE = "732eaa38e9eab942ddb8257cd25fa4f147c053b82972645a2ddc2a990890a25a"
SECOND_BINARY = "75e4ccf33fc8a283e7ce0f9e87db7175b53b4f6295852a6e0404f198b07c3a8f"


FAULT_SOURCE = "f1e86be95be5dab118fb8a121f61b64b3fdb9a6c"
FAULT_DATA = DATA.parent/FAULT_SOURCE[:10]
FAULT_ARCHIVE = "3caac5bfc1cf32298d3230ad3b03d5917a4a1405fe3fb3235472b4ee259615e8"
FAULT_BINARY = "0623a7c1cb2797cd20364ca8feafa11432ad13b39248dce6425bc2c4cf4585f6"


def validate_faults(jobs):
    """Check single-owner veto, fallback packet size and subsequent recovery."""
    require(len(jobs) == 2 and len({j["workflow"] for j in jobs}) == 2, "fault layouts")
    runner = sha((FAULT_DATA/"fault.py.txt").read_bytes())
    for item, ranks in zip(jobs, (2,4), strict=True):
        record = item["receipt"]
        case = record["case"]
        require((case["ranks"], case["workers"], case["side"]) == (ranks,1,4),
                "fault layout")
        require(case["runner"] == runner and case["binary"] == FAULT_BINARY and
                case["source"] == FAULT_SOURCE, "fault build")
        rows = record["rows"]
        require(len(rows) == ranks, "fault coverage")
        owners = 0
        for rank, words in enumerate(rows):
            require(words[:5] == ["CLOCKFAULTS",str(rank),"invalid","rollback","veto"] and
                    words[6:] == ["recertified","2","checkpoints","16"], "veto recovery")
            packet = int(words[5]) - 112*(ranks-1)
            require(0 <= packet <= 8*64 and packet % 8 == 0, "fallback payload")
            owners += 64 - packet//8
        require(owners == 64, "fallback coverage")


def verify_faults():
    data = (FAULT_DATA/"faults.json").read_bytes()
    require(sha(data) == FAULT_ARCHIVE, "fault digest")
    validate_faults(json.loads(data))


def inventory(rows, side, certified):
    """Match the three actual openings and account for each cell once per cut."""
    n = side**3
    ranks = len(rows)
    totals = [0]*3
    received = 0
    cuts = []
    for rank, record in enumerate(rows):
        openings = halo.lines(record, "OPENROWS")
        votes = halo.lines(record, "CAPCLOCK")
        limits = halo.lines(record, "OPENLIMITED")
        require([(int(s[1]), int(s[2])) for s in openings] == [(rank, t) for t in (3, 7, 11)],
                "clock coverage")
        require(len(limits) == len(openings), "opening limiter coverage")
        required = []
        for i, row in enumerate(openings):
            total, own, gas, potential, size = map(int, row[3:])
            require(n == total and 0 <= own <= gas <= potential <= n, "stencil size")
            require(limits[i][1:4] == [*row[1:3], str(own)], "magnetic owners")
            totals[i] += own
            require(size == (0 if certified else (n-own)*8 + 112*(ranks-1)), "clock payload")
            received += size
            cuts.append(row[1:-1])
            required.append(["CAPCLOCK", *row[1:3], "1", str(n), str(own), "0"])
        require(votes == (required if certified else []), "owner certification")
    require(totals == [n]*3, "global clock population")
    return cuts, received


def compare(doc, native, source=SOURCE, binary=BINARY, data=DATA):
    keys = {k for k,*_ in slopes.configurations()}
    cases = doc["cases"]
    require(set(cases) == set(doc["workflows"]) == keys and set(native) == keys-{"fault4"},
            "registered layouts")
    require(len(set(doc["workflows"].values())) == len(keys), "unique allocation")
    prior = halo.DATA/"mpich.zip"
    require(sha(prior.read_bytes()) == halo.ARCHIVE, "baseline hash")
    previous, images = replay.load(prior, "reana.json")
    driver = sha((data/"case.py.txt").read_bytes())
    for name, mode, n, ranks, workers in slopes.configurations():
        item = cases[name]
        spec = item["case"]
        require((spec["side"], spec["mode"], spec["ranks"], spec["workers"]) ==
                (n,mode,ranks,workers) and not spec["wave"], "case layout")
        require(spec["source"] == source and spec["runner"] == driver, "input build")
        if mode == "fault":
            require(spec["binary"] == doc["fault"] and
                    item["faults"] == previous["cases"]["fault4"]["faults"], "rollback")
            continue
        require(spec["binary"] == doc["binary"] == binary and len(item["ranks"]) == ranks, "solver")
        require(sha(native[name]) == item["checkpoint"], "stored bytes")
        if mode in ("serial", "prefix"):
            require(all(not halo.lines(row,"CAPCLOCK") for row in item["ranks"]), "premature vote")
    results = []
    for n in (4,8):
        prefix, serial = f"prefix{n}", f"serial{n}"
        ref = replay.check_files(native, cases, binary, n, prefix)
        replay.history(cases[serial]["ranks"], ref, 0)
        replay.history(cases[prefix]["ranks"], ref[:2], 0)
        old = replay.serial_rows(previous["cases"][serial], n)
        require([v[:-1] for v in ref] == [v[:-1] for v in old], "physical baseline")
        for key in (prefix, serial):
            replay.compare(images[key], native[key], previous["binary"], binary)
        prefix_rows = cases[prefix]["ranks"]
        slopes.inventory(prefix_rows, n, True, 0, 2)
        halo.cover.inventory(prefix_rows, n, True, True)
        halo.retained(prefix_rows, n, True, True)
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
                routes, checks, before, after, _ = halo.cover.inventory(rows, n, False, True)
                peak = halo.retained(rows, n, False, True)
                cuts, received = inventory(rows, n, mode == "restart")
                cost = slopes.costs(rows, n, native[prefix])
                pairs.append((magnetic, routes, checks, before, after, peak, cuts,
                              [halo.lines(row,"PATHSITES") for row in rows],
                              [halo.lines(row,"PATHHALO") for row in rows],
                              received, cost["traffic"]))
            control, voted = pairs
            require(control[:-2] == voted[:-2], "changed owners or geometry work")
            results.append((n,r,control[-2:],voted[-2:]))
    return results


def assignments(rows, offset, steps):
    """Count the exact sorted slice used by each rank on every drift."""
    n = len(rows)
    totals = [0]*steps
    expected = []
    slices = []
    for rank, record in enumerate(rows):
        events = halo.lines(record, "FLUXJOBS")
        faces = halo.lines(record, "MOMENTS")
        require([(v[1],v[2]) for v in events] ==
                [(str(rank), str(t)) for t in range(1,steps+1)], "producer coverage")
        require(len(faces) == len(events), "moment coverage")
        for t,(event,moment) in enumerate(zip(events, faces)):
            own, size = map(int,event[3:])
            require(size == int(moment[-1]) > 0 and moment[1:3] == event[1:3], "epoch size")
            # Invert floor(j * ranks / count), where j is the face job
            # ordinal after sorting by curve and permanent ID.
            lo = (rank*size+n-1)//n
            hi = ((rank+1)*size+n-1)//n
            require(own == hi-lo, "producer cut")
            if rank == 0:
                expected.append(size)
            require(expected[t] == size, "rank sizes")
            totals[t] += own
            slices.append((t+1+offset,rank,own))
    require(totals == expected, "face jobs")
    return sum(totals), max(v[-1] for v in slices)


def crosscheck(first, second):
    require(set(first["workflows"].values()).isdisjoint(second["workflows"].values()),
            "reused allocation")
    results = []
    for name, mode, n, ranks, _ in slopes.configurations():
        if mode == "fault":
            continue
        old = first["cases"][name]["ranks"]
        new = second["cases"][name]["ranks"]
        require(not any(halo.lines(row,"FLUXJOBS") for row in old), "unexpected old producer list")
        if mode == "serial":
            continue
        prefix = mode == "prefix"
        for a,b in zip(old,new,strict=True):
            for tag in ("OPENROWS", "CAPCLOCK", "LIMITED", "OPENLIMITED", "REUSEFITS",
                        "FITSETUP", "OPENSETUP", "MOMENTS", "REOPEN", "PATHSITES", "PATHHALO"):
                require(halo.lines(a,tag) == halo.lines(b,tag), "changed "+tag+" inventory")
        count,peak = assignments(new, 0 if prefix else 2, 2 if prefix else 14)
        if mode == "restart":
            results.append((n,ranks,count,peak))
    return results


def verify():
    verify_faults()
    path = DATA/"mpich.zip"
    require(sha(path.read_bytes()) == ARCHIVE, "archive digest")
    a, first = replay.load(path, "reana.json")
    before = compare(a,first)
    second = OTHER/"mpich.zip"
    require(sha(second.read_bytes()) == SECOND_ARCHIVE, "second archive digest")
    b, next_images = replay.load(second,"reana.json")
    after = compare(b,next_images,FINAL,SECOND_BINARY,OTHER)
    require([(n,r,x[0],y[0]) for n,r,x,y in before] ==
            [(n,r,x[0],y[0]) for n,r,x,y in after], "changed clock work")
    bounds = []
    for n in (4,8):
        rows = replay.serial_rows(b["cases"][f"serial{n}"], n)
        bounds.append((n, *(max(float(row[j]) for row in rows) for j in (16,17,18))))
    return after, crosscheck(a,b), bounds


def tables(results, producers, bounds):
    yield "| Cells | MPI × workers | Baseline clock bytes | Voted clock bytes | Recorded MiB, baseline | Recorded MiB, vote |"
    yield "| --- | --- | ---: | ---: | ---: | ---: |"
    for n,r,(old,a),(new,b) in results:
        yield f"| {n}³ | {r} × {8//r} | {old:,} | {new:,} | {a/2**20:.4f} | {b/2**20:.4f} |"

    yield ""
    yield "| Cells | MPI × workers | Reused face assignments over 14 ticks | Most on one rank per tick |"
    yield "| --- | --- | ---: | ---: |"
    for n,r,count,peak in producers:
        yield f"| {n}³ | {r} × {8//r} | {count:,} | {peak:,} |"

    yield ""
    yield "| Cells | Max. geometric conservation error | Max. absolute budget residual | Max. projection residual |"
    yield "| --- | ---: | ---: | ---: |"
    for n,gcl,budget,projection in bounds:
        yield f"| {n}³ | {gcl:.4e} | {budget:.4e} | {projection:.4e} |"


if __name__ == "__main__":
    print(*tables(*verify()), sep="\n")
