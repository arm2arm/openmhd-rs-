"""Cross-check actual tile occupancy and speculative Lloyd execution against in-order delivery."""
import json
from pathlib import Path
from statistics import median
import sys

from geometry_sample import read, check, sha, require

SOURCE = "8096dcedc4d89c453c9ecc995d8be5b1205893b6"
MODES = ("local", "prefetch")
REFERENCE = "6e89bdfee8f11296ee4a0867841083edf9fa148430b2fca5b26d6273d7828a81"


def scan(folder, side, ranks, job):
    pairs, nodes = [], {}
    for i in range(3):
        part = folder/str(i)
        pair = {}
        for mode in MODES if i != 1 else MODES[::-1]:
            reports = read(part, side, ranks, mode, nodes)
            for rank, record in enumerate(reports):
                lines = (part/f"{mode}-{rank}.txt").read_text().splitlines()
                counts, = [v.split() for v in lines if v.startswith("TILES ")]
                require(counts[1] == str(rank), "tile producer")
                record["work"] = int(counts[2])
                record["tiles"] = list(map(int, counts[3:]))
            pair[mode] = reports
        pairs.append(pair)
    return dict(job=job, side=side, ranks=ranks, source=Path("revision").read_text().strip(),
                verifier=sha(Path(__file__)), binary=sha(Path("driver")), pairs=pairs)


def fixed(row):
    return {k: v for k, v in row.items() if k not in ("ns", "kib")}


def comparable(row):
    return {k: v for k, v in fixed(row).items() if k not in ("tiles", "work", "cpus", "node")}


def verify(case, previous):
    side, ranks = case["side"], case["ranks"]
    history = case["pairs"]
    require(case["source"] == SOURCE and side in (8, 16) and ranks in (1, 2, 4, 8)
            and len(history) == 3, "campaign")
    old, = [r for r in previous["records"] if r["side"] == side and r["ranks"] == ranks]
    reference = [comparable(r) for r in old["pairs"][0]["local"]]
    baseline = [fixed(r) for r in history[0]["local"]]
    for i, pair in enumerate(history):
        require(tuple(pair) == (MODES if i != 1 else MODES[::-1]), "launch order")
        for rows in pair.values():
            check(side, ranks, "local", [{k: v for k, v in r.items() if k not in ("tiles", "work")}
                                         for r in rows])
            require([comparable(r) for r in rows] == reference, "changed geometry or traffic")
            require([fixed(r) for r in rows] == baseline, "changed placement, work or cut")
            require(all(len(r["tiles"]) == side**3//512
                        and all(type(n) is int and 0 <= n <= 512 for n in r["tiles"])
                        and sum(r["tiles"]) == r["work"] == r["owned"] for r in rows), "tile work")
    tiles = list(zip(*(r["tiles"] for r in baseline), strict=True))
    require(all(sum(tile) == 512 for tile in tiles), "incomplete tile")
    result = dict(tiles=[list(t) for t in tiles],
                  active=[sum(n > 0 for n in t) for t in tiles],
                  max_work=sum(max(t) for t in tiles))
    for mode in MODES:
        result[mode] = dict(seconds=median(max(r["ns"] for r in t[mode]) for t in history)/1e9,
                            peak_kib=max(r["kib"] for t in history for r in t[mode]))
    return result


def summarize(jobs, reference):
    require(sorted((r["side"], r["ranks"]) for r in jobs) ==
            [(n, p) for n in (8, 16) for p in (1, 2, 4, 8)], "incomplete matrix")
    require(len({r["job"] for r in jobs}) == 8 and
            len({(r["binary"], r["verifier"]) for r in jobs}) == 1, "different builds")
    return {f'{r["side"]}-{r["ranks"]}': verify(r, reference) for r in jobs}


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    record = scan(folder, *map(int, sys.argv[2:]))
    path = Path("reference.json")
    require(sha(path) == REFERENCE, "geometry reference")
    print(verify(record, json.loads(path.read_bytes())))
    (folder/"record.json").write_text(json.dumps(record, allow_nan=False)+"\n")
