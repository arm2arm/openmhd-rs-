"""Audit the motion lookup payload on every rank and every distributed drift."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"clock-caps"))
import verify_clock as clocks
from allocation import require, sha

SOURCE = "053a5e750efe4b161743dc5cdbae6540afe41d8d"
BINARY = "ac7dd1c21f23adbc558d36e71cfb0273a1c29331892f064ccfb721b990735bb6"
ARCHIVE = "ba26eeb50df52793e70752a442877e12ca532a0bb1e6de6426417f1884e1318b"
DATA = clocks.replay.ROOT/"tests/reference/m3_motion_indices"/SOURCE[:10]
lines = clocks.halo.lines


def payload(stored, total):
    """One u32 per resident row, or two u32 per 32 global ordinals."""
    require(0 <= stored <= total, "row range")
    if stored == total:
        return 0
    return min(4*stored, 8*((total+31)//32))


def indices(record, baseline, rank, n, ticks):
    for tag in ("SCALAR", "MOMENTS", "FLUXJOBS", "OPENROWS", "CAPCLOCK", "LIMITED",
                "OPENLIMITED", "REUSEFITS", "FITSETUP", "OPENSETUP", "REOPEN",
                "PATHSITES", "PATHHALO", "SAMPLES", "OPENSAMPLES"):
        require(lines(record,tag) == lines(baseline,tag), "changed "+tag+" inventory")
    memory = lines(record,"ORDINALS")
    motion = lines(record,"SCALAR")
    moments = lines(record,"MOMENTS")
    require(len(memory) == len(motion) == len(moments) == ticks, "motion coverage")
    for tick, (sizes, rows, faces) in enumerate(zip(memory, motion, moments, strict=True), 1):
        require(sizes[1:3] == rows[1:3] == faces[1:3] == [str(rank), str(tick)], "rank and tick")
        total, count, cells_bytes, faces_bytes = map(int, sizes[3:])
        own, sent, imported, held = map(int, rows[3:])
        require(total == n**3 and count == int(faces[-1]) > 0, "global shape")
        require(0 <= own <= own+imported <= total and sent >= 0, "cell coverage")
        require(cells_bytes == payload(own,total) + payload(imported,total), "cell index")
        require(faces_bytes == payload(held,count), "face index")
        yield (4*(total + count), cells_bytes + faces_bytes, own, sent, imported)


def measure(before, after):
    require(set(before["workflows"].values()).isdisjoint(after["workflows"].values()),
            "reused allocation")
    peaks = {}
    for key, mode, n, ranks, _ in clocks.slopes.configurations():
        if mode in ("serial", "fault"):
            continue
        ticks = 2 if mode == "prefix" else 14
        old = before["cases"][key]["ranks"]
        new = after["cases"][key]["ranks"]
        require(len(old) == len(new) == ranks, "rank count")
        clocks.assignments(new, 0 if mode == "prefix" else 2, ticks)
        drift = [list(indices(new[i], old[i], i, n, ticks)) for i in range(ranks)]
        for rows in zip(*drift, strict=True):
            require(sum(r[2] for r in rows) == n**3, "cell ownership")
            require(sum(r[3] for r in rows) == sum(r[4] for r in rows), "halo balance")
        if mode == "prefix":
            continue
        maxima = tuple(max(row[i] for trace in drift for row in trace) for i in (0,1))
        if mode == "control":
            peaks[n,ranks] = maxima
        else:
            require(peaks[n,ranks] == maxima, "clock-dependent storage")
    return peaks


def verify():
    raw = DATA/"mpich.zip"
    prior = clocks.OTHER/"mpich.zip"
    require(sha(raw.read_bytes()) == ARCHIVE, "archive digest")
    require(sha(prior.read_bytes()) == clocks.SECOND_ARCHIVE, "comparison digest")
    before, _ = clocks.replay.load(prior, "reana.json")
    after, images = clocks.replay.load(raw, "reana.json")
    clocks.compare(after, images, SOURCE, BINARY, DATA)
    return measure(before, after)


def table(peaks):
    yield "| Cells | MPI × workers | Previous index bytes | New index bytes | Reduction |"
    yield "| --- | --- | ---: | ---: | ---: |"
    for (n,r), (old,new) in sorted(peaks.items()):
        yield f"| {n}³ | {r} × {8//r} | {old:,} | {new:,} | {100*(old-new)/old:.2f}% |"


if __name__ == "__main__":
    print(*table(verify()), sep="\n")
