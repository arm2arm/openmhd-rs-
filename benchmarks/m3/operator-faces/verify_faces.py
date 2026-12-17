"""Reproduce the face metric measurements from two independent MPI builds."""
from collections import defaultdict
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "restart"))
from allocation import require
from geometry import verify as parent
from run import metrics, mode_for

SOURCE = "aaa5acdf40b119beb9b8433069c998f36a23e48a"
BINARY = "68fdee9ac14f5ab6f37e36fcaeffcb1ae198842e6654a0e8e4d1b8f39366e153"
DATA = parent.replay.ROOT / "tests/reference/m3_operator_faces" / SOURCE[:10]


def measure(doc, native):
    timings, _ = parent.check_slurm(
        doc, native, source=SOURCE, binary=BINARY, scripts=HERE,
        previous_data=parent.DATA, previous_binary=parent.BINARY, owner_control=True,
    )
    coverage = defaultdict(list)
    allocations = {}
    for key, n, stage, _, ranks, _, variant in parent.plan():
        case = doc["cases"][key]
        mode = mode_for(stage, variant)
        require(case["operator"] == mode, "operator mode")
        if key == "forged4":
            continue
        reference = parent.replay.serial_rows(doc["cases"][f"serial{n}"], n)
        for i, record in enumerate(case["ranks"]):
            rows = metrics(record["operator"], i, stage, mode)
            for tag, step, count, slots, width, used in rows:
                # The first update also solves the opening faces. The
                # synchronization row counts each committed face once.
                opening = (step - 1) % 4 == 0
                end = ((step - 1)//4 + 1)*4
                require(count == int(reference[end-1][12]) and
                        count * (1 + opening) == int(reference[step-1][13]), "face count")
                require(allocations.setdefault((n, mode), (count, slots, width)) ==
                        (count, slots, width), "metric storage changed")
                if mode == "audit" and stage == "resume":
                    coverage[n, ranks, tag].append(used)
    for (n, ranks, tag), counts in coverage.items():
        total = allocations[n, "audit"][0]
        require(len(counts) == ranks * (14 if tag == "OPFACES" else 3), "audit rank coverage")
        require(0 < max(counts) <= total, "empty metric audit")
    require(len(coverage) == 8, "missing audited layout")
    return timings, coverage, allocations


def reana(doc, native):
    parent.check_reana(doc, native, source=SOURCE, data=DATA)
    for n in (4,8):
        for name, stage in (("prefix", "prefix"), ("restart", "resume")):
            for i, record in enumerate(doc["cases"][f"{name}{n}"]["ranks"]):
                rows = [s for s in record["diagnostics"] if s.startswith(("OPFACES ", "OPENFACES "))]
                counts = metrics(rows, i, stage, "audit")
                require(any(t[5] > 0 for t in counts), "MPICH metric reads")


def verify():
    result = measure(*parent.replay.load(DATA/"openmpi.zip", "slurm.json"))
    reana(*parent.replay.load(DATA/"mpich.zip", "reana.json"))
    return result


def tables(timings, coverage, allocations):
    yield "| Cells | MPI ranks | Faces | Drift reads | Reopening reads | Median drift share |"
    yield "| ---: | ---: | ---: | ---: | ---: | ---: |"
    for n,ranks in sorted({(n,r) for n,r,_ in coverage}):
        count = allocations[n,"audit"][0]
        drift = coverage[n,ranks,"OPFACES"]
        start = coverage[n,ranks,"OPENFACES"]
        yield (f"| {n}³ | {ranks} | {count:,} | {min(drift)}–{max(drift)} | "
               f"{min(start)}–{max(start)} | {100*median(drift)/count:.1f}% |")
    yield ""
    yield "| Ranks × workers | Operator metrics | Wall 1 / 2 / 3 (s) | Median wall (s) | Peak MiB | Received MiB | Array bytes |"
    yield "| --- | --- | --- | ---: | ---: | ---: | ---: |"
    summary = parent.summary(timings)
    for r, workers in ((8,2),(96,1)):
        for mode, name, table in (("control", "Stored", "control"), ("distributed", "Shared", "shared")):
            m = summary[f"{mode}{r}"]
            _, capacity, width = allocations[8,table]
            walls = " / ".join(f"{wall:.3f}" for wall in m["walls"])
            yield (f"| {r} × {workers} | {name} | {walls} | {m['wall']:.3f} | {m['peak']:.1f} | "
                   f"{m['traffic']/2**20:.2f} | {capacity * width:,} |")


if __name__ == "__main__":
    print(*tables(*verify()), sep="\n")
