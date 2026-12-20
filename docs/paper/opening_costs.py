"""Reduce per-opening timings from the archived coupled trajectory runs."""
from math import isfinite

from rounds import halo, replay, require, sha


# Case, side, ranks, workers, measured opening ticks within this invocation.
LAYOUTS = (
    ("prefix4", 4, 2, 1, (1,)),
    ("prefix8", 8, 2, 1, (1,)),
    ("restart4", 4, 4, 2, (3, 7, 11)),
    ("restart8", 8, 4, 2, (3, 7, 11)),
    ("restart8r8", 8, 8, 1, (3, 7, 11)),
)


def load():
    path = halo.DATA / "mpich.zip"
    require(sha(path.read_bytes()) == halo.ARCHIVE, "trajectory archive")
    doc, images = replay.load(path, "reana.json")
    halo.compare(doc, images)
    return doc["cases"]


def select(item, layout):
    key, n, size, workers, active = layout
    spec = item["case"]
    mode = "prefix" if key.startswith("prefix") else "restart"
    require(spec["source"] == halo.SOURCE and not spec["wave"]
            and (spec["mode"], spec["side"], spec["ranks"], spec["workers"])
            == (mode, n, size, workers), "opening layout")
    require(len(item["ranks"]) == size, "rank count")
    clocks = list(range(1, 3 if mode == "prefix" else 15))
    samples = {tick: [] for tick in active}
    for rank, record in enumerate(item["ranks"]):
        def read(tag):
            rows = halo.lines(record, tag)
            require(all(len(r) == 12 and int(r[1]) == rank for r in rows), "phase sender")
            require([int(r[2]) for r in rows] == clocks, "phase coverage")
            return rows

        for w, p in zip(read("WINDOW"), read("PHASE"), strict=True):
            tick = int(w[2])
            require((int(p[3]), int(p[4])) == (workers, n**3), "opening workers or cells")
            motion, refresh, proof = map(float, w[9:12])
            total = float(p[7])
            other = total - motion - refresh - proof
            require(all(isfinite(t) and t >= 0 for t in (motion, refresh, proof, other)),
                    "nonfinite or overlapping phases")
            if tick in samples:
                require(int(w[7]) == n**3 and proof > 0 and refresh > 0, "missing opening")
                samples[tick].append((rank, total, proof, motion, refresh, other))
            else:
                require(proof == refresh == 0, "unexpected opening")
    # Keep one coherent observation. Equal durations select the lower rank.
    return [max(rows, key=lambda row: row[1]) for rows in samples.values()]


def table(cases):
    yield "| Interval | Cells | MPI × workers | Mean opening (s) | Path | Motion | Restaging | Other |"
    yield "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |"
    for layout in LAYOUTS:
        key, n, ranks, workers, ticks = layout
        rows = select(cases[key], layout)
        total = sum(row[1] for row in rows)
        values = [sum(row[i] for row in rows) / total for i in range(2, 6)]
        label = "Initial" if len(ticks) == 1 else "Reopened"
        shares = " | ".join(f"{100 * v:.2f}%" for v in values)
        yield f"| {label} | {n}³ | {ranks} × {workers} | {total / len(rows):.3f} | {shares} |"


if __name__ == "__main__":
    print(*table(load()), sep="\n")
