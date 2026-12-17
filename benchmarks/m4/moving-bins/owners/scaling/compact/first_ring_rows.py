"""Verify periodic stencil storage without masking operator or traffic changes."""
from copy import deepcopy
import gzip
import json
from statistics import median

from close_archive import PAIRS
from compare_checkpoints import histories, require
from separation_tables import reading
from setup_rows import recover
from stencil_open import cost, entries


def audit(before, after, *, resumed=False):
    """Match every tick and reopen, replacing only the three checked inventory fields."""
    a, b = before["case"], after["case"]
    if resumed:
        require(a["mode"] == b["mode"] in ("prefix", "restart"), "resume mode")
        for field in ("side", "ranks", "workers", "wave"):
            require(a[field] == b[field], "resume layout")
        reference = before
    else:
        require(a["mode"] == "prior" and b == dict(a, mode="trial"), "layout")
        require(before["checkpoint"] == after["checkpoint"], "final checkpoint")
        # In the previous setup audit 'trial' denotes the sparse operator.
        # Both sides of this comparison already use it.
        reference = dict(before, case=b)
    left, _, _ = recover(reference)
    compact = deepcopy(after)
    count = {"prefix": 2, "restart": 14}.get(b["mode"], 16)
    offset = 2 if b["mode"] == "restart" else 0
    ticks = range(1, count+1)
    reopens = [t for t in ticks if t+offset in (5, 9, 13)]
    totals = {t: [0]*4 for t in ticks}
    received = 0
    for rank, (old, new) in enumerate(zip(before["ranks"], compact["ranks"], strict=True)):
        if not resumed:
            require(old["trace"] == new["trace"], "changed tick or intermediate checkpoint")
        source, target = old["diagnostics"], new["diagnostics"]
        received += cost(target, rank)
        require(cost(source, rank) == cost(target, rank), "receive total")
        faces = entries(source, "PLANES", rank, ticks)
        restore = {}
        for tag, times in (("FITSETUP", ticks), ("OPENSETUP", reopens)):
            full = entries(source, tag, rank, times)
            short = entries(target, tag, rank, times)
            for t in times:
                require(short[t][:6] == full[t][:6], "changed setup")
                total, images, slots = full[t][6:]
                links = 2 * faces[t][0]
                require(slots == links < total and images == 3*total, "full key coverage")
                require(short[t][6:] == [links, 3*links, 0], "first ring coverage")
                restore[tag, t] = full[t][6:]
                if tag == "FITSETUP":
                    # MPICH x86_64 carries one usize per stored sample.
                    values = [total, links, 8*total + images + slots, 8*links + 3*links]
                    for i, value in enumerate(values):
                        totals[t][i] += value
        for i, line in enumerate(target):
            if line.startswith(("FITSETUP ", "OPENSETUP ")):
                fields = line.split()
                fields[-3:] = map(str, restore[fields[0], int(fields[2])])
                target[i] = " ".join(fields)
    right, _, _ = recover(compact)
    left["case"] = right["case"]
    histories(left, right)
    return totals, received


def trials(pairs, cases, runner, driver):
    """Require the same executable and resources, alternating the execution order."""
    require(len(pairs) == 6 and len({p["workflow"] for p in pairs}) == 6, "timing workflows")
    samples = []
    for i, p in enumerate(pairs):
        spec = p["spec"]
        order = ["prior", "trial"] if i % 2 == 0 else ["trial", "prior"]
        require(spec["trial"] == i and spec["order"] == order, "timing order")
        require(spec["runner"] == runner and spec["pair"] == driver, "timing runner")
        require(set(p["results"]) == set(spec["cases"]) == set(order), "pair members")
        row = []
        for tag in ("prior", "trial"):
            base = cases[tag+"-n8-r4-t2"]
            require(spec["cases"][tag] == base["case"], "timing case")
            _, wall = reading(p["results"][tag], base)
            row.append(wall)
        samples.append(row)
    return samples


def tables(cases, samples):
    yield "| Side | Ranks × workers | Full samples | Direct samples | Full bytes | Direct bytes | Saved | Bytes received |"
    yield "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"
    for side, ranks, workers in PAIRS:
        suffix = f"-n{side}-r{ranks}-t{workers}"
        by_tick, received = audit(cases["prior"+suffix], cases["trial"+suffix])
        all_keys, direct, old, new = by_tick[4]
        yield (f"| {side}³ | {ranks} × {workers} | {all_keys:,} | {direct:,} | "
               f"{old:,} | {new:,} | {1-new/old:.1%} | {received:,} |")
    yield "| Pair | First | Full keys (s) | First ring (s) |"
    yield "| --- | --- | ---: | ---: |"
    for i, (a, b) in enumerate(samples):
        first = "First ring" if i % 2 else "Full keys"
        yield f"| {i+1} | {first} | {a:.3f} | {b:.3f} |"
    a, b = map(median, zip(*samples, strict=True))
    yield f"| Median | Both | {a:.3f} | {b:.3f} |"


def slurm_table(folder):
    records = json.loads(gzip.decompress((folder / "slurm.json.gz").read_bytes()))
    yield "| Storage | Nodes | Ranks per node | Wall time (s) | Application bytes received |"
    yield "| --- | ---: | ---: | ---: | ---: |"
    names = {"serial": "Serial", "prior": "Full keys", "trial": "First ring"}
    for label in ("serial", "one", "prior", "two", "all96"):
        case = records[label]
        ranks, nodes = case["ranks"], case["nodes"]
        total = 0 if label == "serial" else sum(cost(r["diagnostics"], i) for i, r in enumerate(ranks))
        yield (f"| {names[case['mode']]} | {nodes} | {len(ranks)//nodes} | "
               f"{case['seconds']:.3f} | {total:,} |")


if __name__ == "__main__":
    from test_close_first_ring import DATA, FirstRing

    FirstRing.setUpClass()
    print(*tables(FirstRing.cases, FirstRing.measure()), *slurm_table(DATA), sep="\n")
