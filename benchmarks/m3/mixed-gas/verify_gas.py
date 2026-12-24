"""Verify the stored local gas and ordered-field deliveries on mixed ticks."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"incident-clocks"))
import verify_incident as clocks
from allocation import require, sha

lines, replay = clocks.lines, clocks.replay
SOURCE = "6bf824bccf5b5ea15c2d8bc2957add7bd39a253e"
BINARY = "e40a3ad179b1c5270389cb82dd4edaf8bcf133b244f824d7bb34da4d533e2892"
ARCHIVE = "04ee01a916e7452a3b492460c695a44799ee1d30728a05a28b8aa3d254b764d4"
DATA = replay.ROOT/"tests/reference/m3_mixed_gas"/SOURCE[:10]


def records(old, row, rank, n, size, offset, ticks, kind):
    steps = [t for t in range(1,ticks+1) if (t+offset)%4 != 0]
    routes = lines(row,kind+"ROUTE")
    current = lines(row,kind)
    previous = lines(old,kind)
    require(len(routes) == len(current) == len(previous) == len(steps), "mixed coverage")
    for step,route,actual,ref in zip(steps,routes,current,previous,strict=True):
        require(len(route) == 10 and len(ref) == 8 and route[1:8] == actual[1:],
                "cell delivery")
        require(route[1:3] == [str(rank), str(step)] and actual == ref, "predecessor")
        cells, local, kept, incoming, sent, allocated, dense = map(int,route[3:])
        require(cells == n**3 and 0 <= local == kept <= cells and
                0 <= incoming <= cells-local and 0 <= sent <= (size-1)*local, "cell counts")
        require(dense == 32*cells and allocated%8 == 0 and
                allocated >= 48*size + 8*(local+kept+incoming+sent), "cell list capacity")
        yield cells,local,kept,incoming,sent,allocated,dense


def measure(old, after):
    peaks,controls = {}, {}
    for key, mode, n, size, _ in clocks.clocks.slopes.configurations():
        if mode in ("serial","fault"):
            continue
        offset, ticks = (0,2) if mode == "prefix" else (2,14)
        prior, latest = (doc["cases"][key]["ranks"] for doc in (old,after))
        for a,b in zip(prior,latest,strict=True):
            for name in ("POTENTIAL", "FOLD", "MEAN"):
                require(lines(a,name) == lines(b,name), "changed "+name+" inventory")
        capacities = []
        for kind in ("GAS","FIELD"):
            series = [list(records(prior[r],latest[r],r,n,size,offset,ticks,kind)) for r in range(size)]
            for rows in zip(*series,strict=True):
                _, local, kept, got, sent, _, _ = map(sum,zip(*rows,strict=True))
                require(local == n**3 == kept and got == sent, "cell transfer balance")
            if mode == "control":
                controls[n,size,kind] = series
            elif mode == "restart":
                require(series == controls[n,size,kind], "changed clock mode")
                capacities.append(max(row[5] for trace in series for row in trace))
        if mode == "restart":
            peaks[n,size] = (32*n**3,*capacities)
    return peaks


def verify():
    current = DATA/"mpich.zip"
    prior = clocks.FINAL/"mpich.zip"
    require(sha(current.read_bytes()) == ARCHIVE, "archive digest")
    require(sha(prior.read_bytes()) == clocks.SECOND_ARCHIVE, "comparison digest")
    before, old = replay.load(prior,"reana.json")
    after, new = replay.load(current,"reana.json")
    def workflows(doc):
        return set(doc["workflows"].values()) | {doc["migration"]["workflow"]}
    require(workflows(before).isdisjoint(workflows(after)), "reused predecessor")
    clocks.clocks.compare(after, new, SOURCE, BINARY, DATA)
    clocks.migration(after, SOURCE, DATA)
    for name in old:
        replay.compare(old[name], new[name], clocks.SECOND_BINARY, BINARY)
    clocks.faces.measure(before, after)
    clocks.measure(before,after)
    clocks.sample_routes(after)
    return measure(before,after)


def table(peaks):
    yield "| Cells | MPI × workers | Previous minimum per list | Gas peak | Field peak | Gas reduction | Field reduction |"
    yield "| --- | --- | ---: | ---: | ---: | ---: | ---: |"
    for (n,r), (old,gas,field) in sorted(peaks.items()):
        yield (f"| {n}³ | {r} × {8//r} | {old:,} | {gas:,} | {field:,} | "
               f"{100*(old-gas)/old:.2f}% | {100*(old-field)/old:.2f}% |")


if __name__ == "__main__":
    print(*table(verify()),sep="\n")
