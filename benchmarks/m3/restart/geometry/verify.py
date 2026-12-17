"""Reproduce the geometry and face-work checks from anonymized rank logs."""
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import replay
from allocation import require, sha
from geometry.run import work

SOURCE = "d689bffc34b3bf3f6af7ae3ab67f0f7bef8d73f6"
BINARY = "e8c4b76590ca64c0bc5abe7270a5ab1c16d92d6d431ae731844b5c36e1520b44"
DATA = replay.ROOT / "tests/reference/m3_restart_geometry" / SOURCE[:10]


def plan():
    # name, side, stage, threads per rank, ranks, reader, assembly
    yield "serial8", 8, "serial", 1, 1, -1, "fresh"
    yield "serial4", 4, "serial", 1, 1, -1, "fresh"
    yield "small2", 4, "prefix", 2, 2, -1, "fresh"
    yield "small4", 4, "resume", 2, 4, 3, "audit"
    yield "forged4", 4, "resume", 2, 4, 3, "distributed"
    yield "idle", 4, "resume", 1, 96, 4, "audit"
    yield "p8", 8, "prefix", 2, 8, -1, "fresh"
    yield "p96", 8, "prefix", 1, 96, -1, "fresh"
    yield "audit96", 8, "resume", 1, 96, 95, "audit"
    yield "audit8", 8, "resume", 2, 8, 7, "audit"
    for i in (1, 2, 3):
        order = ["control", "distributed"]
        if i == 2:
            order.reverse()
        for ranks in (96, 8):
            reader = (ranks-1, 0, ranks//2)[i-1]
            for mode in order:
                yield f"{mode}{ranks}-{i}", 8, "resume", 1 if ranks == 96 else 2, ranks, reader, mode


def check_order(table, cases):
    # The serial controls ran on separate nodes. The first two-node job
    # requires both branches of the dependency chain to be complete.
    replay.schedule(table, cases)
    require(replay.seconds(table["serial8"][2]) <= replay.seconds(table["idle"][1]), "serial gate")


def compare_baseline(native, refs, binary, previous_data, previous_binary):
    previous, images = replay.load(previous_data / "openmpi.zip", "slurm.json")
    for n in (4, 8):
        old = replay.serial_rows(previous["cases"][f"serial{n}"], n)
        require([v[:-1] for v in refs[n]] == [v[:-1] for v in old], "same serial diagnostics")
    for key in ("serial4", "serial8", "p8", "small2"):
        replay.compare(images[key], native[key], previous_binary, binary)


def check_slurm(doc, native, *, source=SOURCE, binary=BINARY, scripts=HERE,
                previous_data=replay.DATA, previous_binary=replay.BINARY,
                owner_control=False):
    cases = doc["cases"]
    expected = list(plan())
    require(set(cases) == {x[0] for x in expected}, "control and pair inventory")
    check_order(doc["schedule"], {x[0]: cases[x[0]] for x in expected})
    for name in ("job.sh", "submit.sh", "case.py", "run.py"):
        base = scripts if name in ("run.py", "case.py") else HERE
        require(sha((base/name).read_bytes()) == doc["inputs"][name], "submitted script")
    require(doc["inputs"]["rank.py"] == sha((replay.PRIOR/"slurm_case.py.txt").read_bytes()),
            "binding script")
    require(doc["inputs"]["allocation.py"] == sha((HERE.parent/"allocation.py").read_bytes()),
            "allocation script")
    refs = {n: replay.check_files(native, cases, binary, n, p) for n,p in ((4,"small2"),(8,"p8"))}
    compare_baseline(native, refs, binary, previous_data, previous_binary)
    inventory, timings = {}, {}
    for key, n, stage, workers, ranks, reader, mode in expected:
        data = cases[key]
        nodes = 2 if ranks >= 8 else 1
        require(data["binary"] == binary and data["source"] == source, "Slurm identity")
        require(data["runner"] == doc["inputs"]["allocation.py"], "allocation identity")
        require(data["side"] == n and data["name"] == key and data["stage"] == stage, "case")
        require(data["nodes"] == nodes and data["workers"] == workers, "requested layout")
        require((data["reader"],data["assembly"]) == (reader,mode), "reader and assembly")
        if key == "forged4":
            require(data["mode"] == "forged", "tampered run")
            replay.reject(data, native["small2"], key)
            continue
        pending = native["small2" if n == 4 else "p8"]
        require(data["before"] == (sha(pending) if stage == "resume" else None), "restart file")
        require(data["mode"] == ("collective" if stage == "resume" else "fresh"), "reader mode")
        records = data["ranks"]
        require(len(records) == ranks, "rank count")
        replay.placement(records, nodes, workers)
        offset = 2 if stage == "resume" else 0
        stop = 2 if stage == "prefix" else 16
        replay.history(records, refs[n][offset:stop], offset)
        target = pending if stop == 2 else native[f"serial{n}"]
        require(data["size"] == len(target) and data["checkpoint"] == sha(target), "output")
        entries = work(records, n, "distributed" if owner_control and mode == "control" else mode)
        if entries:
            if key == "idle":
                require(entries[reader][0] == 0 and sum(x[0] == 0 for x in entries) == 32,
                        "idle clip reader")
            cells, faces, planes, kept, size = entries[0][2]
            require(cells == n**3 and all(int(row[13]) > 0 for row in refs[n]), "active geometry")
            require(faces == int(refs[n][0][13])//2, "parent face count")
            jobs = tuple((v[0],v[1]) for v in entries)
            require(inventory.setdefault((n,ranks), (entries[0][2],jobs)) == (entries[0][2],jobs),
                    "assignment changed across trials")
        if offset:
            stats = replay.timings(records, reader, pending)
            stats["wall"] = data["elapsed_ns"]/1e9
            require(stats["restart"] < stats["wall"], "restart wall")
            if entries:
                for rank, entry in zip(records, entries):
                    require(sum(entry[3]) <= int(rank["timing"][0].split()[7]), "nested timers")
                stats["owner"] = [max(v[3][j] for v in entries)/1e9 for j in range(3)]
            if mode != "audit":
                timings[key] = stats
    return timings, inventory


def check_reana(doc, native, *, source=SOURCE, data=DATA):
    replay.mpich(doc, native, source=source, runner=data/"mpich_case.py.txt")
    for n in (4, 8):
        rows = doc["cases"][f"restart{n}"]["ranks"]
        ranks = [dict(parent=[s for s in r["diagnostics"] if s.startswith("PARENT ")]) for r in rows]
        entries = work(ranks, n, "audit")
        ref = replay.serial_rows(doc["cases"][f"serial{n}"], n)
        require(len(entries) == 4 and entries[0][2][0] == n**3, "MPICH clipping")
        require(entries[0][2][1] == int(ref[0][13])//2, "MPICH face count")
        for record, entry in zip(rows, entries):
            timing, = [s for s in record["diagnostics"] if s.startswith("RESTART ")]
            require(sum(entry[3]) <= int(timing.split()[7]), "MPICH nested timers")


def summary(timings):
    result = {}
    for r in (8,96):
        for method in ("control","distributed"):
            key = f"{method}{r}"
            batch = [timings[f"{key}-{i}"] for i in (1,2,3)]
            mid = {k:median(t[k] for t in batch) for k in ("wall","restart","traffic","peak")}
            mid["parent"] = median(t["phases"][1] for t in batch)
            mid["walls"] = [t["wall"] for t in batch]
            if method == "distributed":
                mid["owner"] = list(map(median, zip(*(t["owner"] for t in batch))))
            result[key] = mid
    return result


def tables(timings, inventory):
    yield "| Cells | Ranks | Clips per rank | Face solves per rank | Faces | Certificate bytes |"
    yield "| ---: | ---: | ---: | ---: | ---: | ---: |"
    for (n,r), (info,jobs) in sorted(inventory.items()):
        spans = []
        for items in zip(*jobs):
            lo,hi = min(items),max(items)
            spans.append(str(lo) if lo == hi else f"{lo}–{hi}")
        yield f"| {n}³ | {r} | {spans[0]} | {spans[1]} | {info[1]:,} | {info[-1]:,} |"
    yield ""
    yield "| Ranks × workers | Parent | Wall 1 / 2 / 3 (s) | Median wall (s) | Restart (s) | Parent (s) | Peak MiB | Received MiB |"
    yield "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |"
    result = summary(timings)
    for r, w in ((8,2),(96,1)):
        for mode, name in (("control","Replicated"),("distributed","Distributed")):
            m = result[f"{mode}{r}"]
            runs = " / ".join(f"{wall:.3f}" for wall in m["walls"])
            yield (f"| {r} × {w} | {name} | {runs} | {m['wall']:.3f} | {m['restart']:.3f} | "
                   f"{m['parent']:.3f} | {m['peak']:.1f} | {m['traffic']/2**20:.2f} |")


def verify():
    timings, inventory = check_slurm(*replay.load(DATA/"openmpi.zip", "slurm.json"))
    check_reana(*replay.load(DATA/"mpich.zip", "reana.json"))
    return timings, inventory


if __name__ == "__main__":
    print(*tables(*verify()), sep="\n")
