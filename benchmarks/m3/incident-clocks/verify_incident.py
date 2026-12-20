"""Reproduce the face clock comparison from the two pinned MPI campaigns."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"peer-faces"))
import verify_faces as faces
from allocation import require, sha

clocks, lines = faces.clocks, faces.lines
replay = clocks.replay
SOURCE = "ad0482cbeea53ce9dd8e9f9dfceaa50e6296175d"
BINARY = "8b4ed0fc4f8d28fb2dfb180683769ec63e4a55ff8bb42347ae950a345658091c"
ARCHIVE = "31ec9c13bd31dbf41290562779b6616beff93b0323dfa028050417937a123c4f"
DATA = replay.ROOT/"tests/reference/m3_incident_clocks"/SOURCE[:10]


def records(current, previous, rank, ticks):
    cursors = lines(current, "FACECLOCK")
    sweeps = lines(current, "SWEEPS")
    prior = lines(previous, "SWEEPS")
    routes = lines(current, "ROUTE")
    require(len(cursors) == len(sweeps) == len(prior) == len(routes) == ticks, "clock coverage")
    for step, (c, s, p, r) in enumerate(zip(cursors, sweeps, prior, routes, strict=True), 1):
        require(len(c) == 5 and len(s) == len(p) == 7 and len(r) == 11, "clock shape")
        require(c[1:3] == s[1:3] == r[1:3] == [str(rank), str(step)], "rank and tick")
        total, stored = map(int, c[3:])
        require(s[:-1] == p[:-1], "prior sweeps")
        require(0 <= stored <= total and total == int(s[5]) == int(r[4]), "global faces")
        require(stored == int(s[3]), "swept faces")
        # At a synchronized retirement the count *after* the tick is zero.
        # The cursor census, the sweeps and the delivery precede retirement.
        require(stored == int(r[6])+int(r[7]), "incident deliveries")
        offset = 0 if ticks == 2 else 2
        require(int(r[3]) == (0 if (step+offset)%4 == 0 else stored),
                "retained records")
        yield total, stored


def measure(before, after):
    controls, peaks = {}, {}
    for key, mode, n, size, _ in clocks.slopes.configurations():
        if mode == "fault":
            continue
        old, new = (doc["cases"][key]["ranks"] for doc in (before,after))
        for a,b in zip(old,new,strict=True):
            def physical(row):
                return [s.split()[:-1] if s.startswith("TICK ") else s.split()
                        for s in row["trace"]]
            require(physical(a) == physical(b), "changed history")
        if mode == "serial":
            continue
        ticks = 2 if mode == "prefix" else 14
        require(len(new) == size, "rank count")
        series = [list(records(new[r],old[r],r,ticks)) for r in range(size)]
        for rows in zip(*series, strict=True):
            totals, local = zip(*rows)
            require(len(set(totals)) == 1 and totals[0] <= sum(local) <= 2*totals[0],
                    "subscriber count")
        if mode == "prefix":
            continue
        if mode == "control":
            controls[n,size] = series
        else:
            require(series == controls[n,size], "clock mode")
            peaks[n,size] = tuple(max(row[i] for trace in series for row in trace) for i in (0,1))
    return peaks


def migration(doc, source=SOURCE, data=DATA):
    case = doc["migration"]
    receipt = case["receipt"]
    spec = receipt["case"]
    require(case["workflow"] not in doc["workflows"].values(), "reused migration")
    require(spec["source"] == source and spec["binary"] == doc["fault"] and
            spec["runner"] == sha((data/"fault.py.txt").read_bytes()), "migration provenance")
    require((spec["mode"],spec["ranks"],spec["workers"]) == ("fault",4,1),
            "migration layout")
    require(receipt["faults"] == [[
        f"METRIC {r} field mean action retry",
        f"WORK {r} mismatch",
        f"ASSEMBLY {r} scale row column retry",
        f"PASSED {r} idle summary row column product sum gas fold field moment face rate history writer retry"
    ] for r in range(4)], "migration rollback")


def verify():
    current = DATA/"mpich.zip"
    prior = faces.SECOND/"mpich.zip"
    require(sha(current.read_bytes()) == ARCHIVE, "archive digest")
    require(sha(prior.read_bytes()) == faces.NEW_ARCHIVE, "comparison digest")
    before, old = replay.load(prior, "reana.json")
    after, new = replay.load(current, "reana.json")
    require(set(before["workflows"].values()).isdisjoint(after["workflows"].values()),
            "reused predecessor")
    clocks.compare(after, new, SOURCE, BINARY, DATA)
    migration(after)
    for name in old:
        replay.compare(old[name], new[name], faces.NEW_BINARY, BINARY)
    faces.measure(before, after)
    return measure(before, after)


def table(peaks):
    yield "| Cells | MPI × workers | Global faces | Peak resident | Previous cursor bytes | Peak cursor bytes | Fewer visits per pass |"
    yield "| --- | --- | ---: | ---: | ---: | ---: | ---: |"
    for (n,r), (total,stored) in sorted(peaks.items()):
        yield f"| {n}³ | {r} × {8//r} | {total:,} | {stored:,} | {4*total:,} | {4*stored:,} | {100*(total-stored)/total:.2f}% |"


def manuscript(peaks):
    total, stored = peaks[8,8]
    return (f"The [individual timestep comparison](../../benchmarks/m3/incident-clocks/README.md) "
            f"counted visits in two loops that apply committed and predicted fluxes. "
            f"For the 8³ restart on eight MPI ranks, each loop visited at most {stored:,} of "
            f"{total:,} faces per rank and tick. The rank histories and the numerical contents "
            f"of the checkpoints were unchanged. The global list of endpoints is still needed "
            f"to construct the schedule.")


SECOND = "78f1289d9a44bc0128ef1bf838a36b4e969d3f36"
FINAL = replay.ROOT/"tests/reference/m3_incident_clocks"/SECOND[:10]
SECOND_BINARY = "790d06976c2a45bf2dca56e7d44747d040b7f9a174903b9ab9d91ff4be3358cb"
SECOND_ARCHIVE = "3b48fb35abc07c3c8f7601fe17b6db8aacd1f86ee706a20b8ba7ebdfb11fe204"


def potentials(row, rank, n, size, offset, ticks):
    expected = [t for t in range(1, ticks+1) if (t+offset)%4 != 0]
    routes = lines(row,"POTROUTE")
    actual = lines(row,"POTENTIAL")
    require(len(routes) == len(actual) == len(expected), "potential coverage")
    for step,p,a in zip(expected,routes,actual,strict=True):
        require(len(p) == 10 and len(a) == 8 and p[1:8] == a[1:], "potential delivery")
        require(p[1:3] == [str(rank), str(step)], "potential rank and tick")
        total, local, kept, incoming, sent, allocated, dense = map(int, p[3:])
        require(total == n**3 and 0 <= local == kept <= total and
                0 <= incoming <= total-local and 0 <= sent <= (size-1)*local, "potential counts")
        require(dense == 32*total and allocated%8 == 0 and
                allocated >= 48*size + 8*(local+kept+incoming+sent), "potential storage")
        yield (total, local, kept, incoming, sent, allocated, dense)


def sample_routes(after):
    controls, peaks = {}, {}
    for key, mode, n, size, _ in clocks.slopes.configurations():
        if mode in ("serial","fault"):
            continue
        offset, ticks = (0,2) if mode == "prefix" else (2,14)
        ranks = after["cases"][key]["ranks"]
        series = [list(potentials(row,r,n,size,offset,ticks)) for r,row in enumerate(ranks)]
        for rows in zip(*series, strict=True):
            _, local, kept, got, sent, _, _ = map(sum,zip(*rows,strict=True))
            require(local == n**3 == kept and got == sent, "potential balance")
        if mode == "prefix":
            continue
        if mode == "control":
            controls[n,size] = series
        else:
            require(series == controls[n,size], "clock-dependent magnetic requests")
            peaks[n,size] = tuple(max(row[i] for trace in series for row in trace) for i in (6,5))
    return peaks


def magnetic_table(peaks):
    yield "| Cells | MPI × workers | Previous minimum bytes | Peak local list bytes | Minimum reduction |"
    yield "| --- | --- | ---: | ---: | ---: |"
    for (n,r), (old,new) in sorted(peaks.items()):
        yield f"| {n}³ | {r} × {8//r} | {old:,} | {new:,} | {100*(old-new)/old:.2f}% |"


def verify_magnetic():
    previous = DATA/"mpich.zip"
    final = FINAL/"mpich.zip"
    require(sha(previous.read_bytes()) == ARCHIVE, "first digest")
    require(sha(final.read_bytes()) == SECOND_ARCHIVE, "second digest")
    before, old = replay.load(previous,"reana.json")
    after, new = replay.load(final,"reana.json")
    def workflows(doc):
        return set(doc["workflows"].values()) | {doc["migration"]["workflow"]}
    require(workflows(before).isdisjoint(workflows(after)), "reused clock workflow")
    clocks.compare(after, new, SECOND, SECOND_BINARY, FINAL)
    migration(after, SECOND, FINAL)
    for name in old:
        replay.compare(old[name], new[name], BINARY, SECOND_BINARY)
    faces.measure(before, after)
    return measure(before, after), sample_routes(after)


def magnetic_sentence(peaks):
    old,new = peaks[8,8]
    return (f"On the same eight-rank layout, the peak allocation per rank for the "
            f"[magnetic sample delivery lists](../../benchmarks/m3/incident-clocks/README.md#magnetic-samples) "
            f"was {new:,} bytes. The earlier global owner array and recipient headers "
            f"alone required {old:,} bytes. This counts the lists used to transfer the vector "
            f"potential and cleaning scalar between synchronizations. It excludes planning "
            f"buffers and the underlying gas and mesh data.")


if __name__ == "__main__":
    result = verify()
    additional, magnetic = verify_magnetic()
    require(result == additional, "changed face clock peak")
    print(*table(result), sep="\n")
    print(*magnetic_table(magnetic), sep="\n")
    print(manuscript(result))
    print(magnetic_sentence(magnetic))
