"""Audit MPI face deliveries against the preceding global route and serial states."""
from pathlib import Path
import json
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"motion-indices"))
import verify_indices as indices
from allocation import require, sha

clocks, lines = indices.clocks, indices.lines
NEW_SOURCE = "ac2f709bef49e94a3f7ceacfa247522416360cdb"
NEW_BINARY = "d63b4154920a073a4b778d94f1c2dc113d3693a498ce4afc290d2c24c73778c1"
NEW_ARCHIVE = "efb4f74f10513a7c92cfb360a0f1a5457f172b2de84f48a56f9cdee1be84d491"
CONTROLS = "52952e11fa005c72dc8555311d248879bf4798a8363836c15795e349e9afe423"
TIMINGS = "cbd4631ab3e6d05dc0003192d7796f4251eb47be4892e524f5a003ffc827e5f8"
SECOND = clocks.replay.ROOT/"tests/reference/m3_peer_faces"/NEW_SOURCE[:10]
SOURCE = "b402cec3569513d52847e48a362574cd00e20eb0"
BINARY = "16b660baf4fd9b6dc012ec3f34631c9971367737bb1b57b69362dc4ada5d8efe"
ARCHIVE = "1962049b26416ae760044e2a75d75b15e34b0b27bfee3c43798b7aa9e1d64f42"
DATA = clocks.replay.ROOT/"tests/reference/m3_peer_faces"/SOURCE[:10]


def records(current, previous, rank, size, ticks):
    faces = lines(current, "FACEROUTE")
    route = lines(current, "ROUTE")
    old = lines(previous, "ROUTE")
    require(len(faces) == len(route) == len(old) == ticks, "route coverage")
    for step, (f, r, o) in enumerate(zip(faces, route, old, strict=True), 1):
        require(len(f) == 10 and len(r) == len(o) == 11, "route shape")
        require(f[1:3] == r[1:3] == [str(rank), str(step)], "rank and tick")
        # Exclude only the two unrelated transfer byte counters. They
        # are checked separately by the restart and owner-clock audits.
        require(r[:9] == o[:9] and f[3:8] == r[4:9], "changed face route")
        total, produced, kept, incoming, sent, allocated, dense = map(int, f[3:])
        begin = (rank*total+size-1)//size
        end = ((rank+1)*total+size-1)//size
        require(total > 0 and produced == end-begin and 0 <= kept <= produced,
                "producer cut")
        require(0 <= incoming <= total-produced and produced <= kept+sent <= 2*produced,
                "distinct recipients")
        require(dense == 32*total and allocated % 8 == 0 and
                48*size + 8*(produced+kept+sent+incoming) <= allocated < dense,
                "route storage")
        yield (total, produced, kept, incoming, sent, allocated, dense)


def balance(rows):
    total = rows[0][0]
    require(all(r[0] == total for r in rows) and sum(r[1] for r in rows) == total,
            "face coverage")
    require(sum(r[3] for r in rows) == sum(r[4] for r in rows), "remote balance")
    require(total <= sum(r[2]+r[3] for r in rows) <= 2*total, "endpoint coverage")


def measure(before, after):
    indices.measure(before, after)
    peaks = {}
    controls = {}
    for key, mode, n, size, _ in clocks.slopes.configurations():
        if mode in ("serial", "fault"):
            continue
        ticks = 2 if mode == "prefix" else 14
        old = before["cases"][key]["ranks"]
        new = after["cases"][key]["ranks"]
        series = [list(records(new[r],old[r],r,size,ticks)) for r in range(size)]
        for rows in zip(*series, strict=True):
            balance(rows)
        if mode == "prefix":
            continue
        if mode == "control":
            controls[n,size] = series
        else:
            require(series == controls[n,size], "clock-dependent route")
            peak = tuple(max(row[i] for trace in series for row in trace) for i in (6,5))
            peaks[n,size] = peak
    return peaks


def transport():
    data = (SECOND/"controls.json").read_bytes()
    require(sha(data) == CONTROLS, "transport archive")
    checks = json.loads(data)
    runner = sha((SECOND/"contract.py.txt").read_bytes())
    require(checks["source"] == NEW_SOURCE and len(checks["runs"]) == 8,
            "transport build")
    unique = {checks["build"]}
    for mode in ("full","sparse"):
        for selector in ("mismatch","range","routing","producer-error"):
            item = checks["runs"][f"halo-{mode}-{selector}"]
            case = item["receipt"]["case"]
            unique.add(item["workflow"])
            require(case["source"] == NEW_SOURCE and case["binary"] == checks["binary"]
                    and case["runner"] == runner, "transport provenance")
            require((case["mode"], case["selector"], case["ranks"], case["workers"]) ==
                    (mode, selector, 4, 1), "transport layout")
            require(item["receipt"]["rows"] ==
                    [f"verified {selector} {mode} rank={i}" for i in range(4)],
                    "transport result")
    require(len(unique) == 9, "duplicated control")


def verify():
    transport()
    raw = DATA/"mpich.zip"
    final = SECOND/"mpich.zip"
    prior = indices.DATA/"mpich.zip"
    require(sha(raw.read_bytes()) == ARCHIVE, "archive digest")
    require(sha(prior.read_bytes()) == indices.ARCHIVE, "comparison digest")
    require(sha(final.read_bytes()) == NEW_ARCHIVE, "combined archive digest")
    before, _ = clocks.replay.load(prior, "reana.json")
    after, images = clocks.replay.load(raw, "reana.json")
    updated, checkpoints = clocks.replay.load(final, "reana.json")
    clocks.compare(after, images, SOURCE, BINARY, DATA)
    clocks.compare(updated, checkpoints, NEW_SOURCE, NEW_BINARY, SECOND)
    peaks = measure(before, after)
    require(measure(after, updated) == peaks, "changed peak storage")
    require(set(before["workflows"].values()).isdisjoint(updated["workflows"].values()),
            "reused predecessor")
    for key, mode, _, _, _ in clocks.slopes.configurations():
        if mode in ("serial","fault"):
            continue
        def routes(doc):
            return [lines(r,"FACEROUTE") for r in doc["cases"][key]["ranks"]]
        require(routes(after) == routes(updated), "changed magnetic delivery")
    return peaks


def paired(rows):
    require(len(rows) == 48, "timing coverage")
    results = {}
    for i, labels in enumerate((4,8,96)):
        times = [[],[]]
        for j in range(16):
            p, k, grouped, batch, ns = rows[16*i+j]
            require(p == labels and k == j//2 and grouped == (j//2+j)%2 and batch == 32,
                    "timing order")
            require(type(ns) is int and ns > 0, "positive elapsed time")
            times[grouped].append(ns/(batch*1000))
        a,b = times
        results[labels] = median(a),median(b),median(100*(y/x-1) for x,y in zip(a,b,strict=True))
    return results


def durations():
    raw = (SECOND/"magnetic.json").read_bytes()
    require(sha(raw) == TIMINGS, "timing digest")
    data = json.loads(raw)
    require(data["source"] == NEW_SOURCE and data["profile"]["CARGO_PROFILE_TEST_OPT_LEVEL"] == "1",
            "timing build")
    return paired(data["timings"])


def timing_table(times):
    yield "| Receiver labels | Explicit µs | Grouped µs | Median paired change |"
    yield "| ---: | ---: | ---: | ---: |"
    for labels,(a,b,change) in sorted(times.items()):
        yield f"| {labels} | {a:.2f} | {b:.2f} | {change:+.2f}% |"


def table(peaks):
    yield "| Cells | MPI × workers | Previous minimum bytes | Local capacity bytes | Minimum reduction |"
    yield "| --- | --- | ---: | ---: | ---: |"
    for (n,r), (old,new) in sorted(peaks.items()):
        yield f"| {n}³ | {r} × {8//r} | {old:,} | {new:,} | {100*(old-new)/old:.2f}% |"


def manuscript(peaks, times):
    old,new = peaks[8,8]
    a,b,change = times[96]
    return (f"In a [separate comparison](../../benchmarks/m3/peer-faces/README.md), "
            f"the 8³ Lloyd restart on eight MPI ranks used at most {new:,} bytes per rank for "
            f"the moving face delivery lists. The previous owner array and per-face headers "
            f"alone required at least {old:,} bytes. Both versions assigned one solve per face "
            f"and reproduced the serial final checkpoint within each build. "
            f"A single-process test on an 8³ periodic grid grouped magnetic sample requests "
            f"by receiver. With 96 synthetic receiver labels the median time per plan changed "
            f"from {a:.2f} to {b:.2f} µs ({change:+.2f}% median paired change over eight rounds). "
            f"This measurement excludes MPI communication, numerical fits and the advance. "
            f"The label count describes the request graph. Inter-node performance still requires "
            f"a distributed run.")


if __name__ == "__main__":
    peaks, times = verify(), durations()
    print(*table(peaks), sep="\n")
    print(*timing_table(times), sep="\n")
    print(manuscript(peaks, times))
