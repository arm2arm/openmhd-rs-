"""Reproduce the two fixed-layout timing experiments in the methods paper."""
import json
import math
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
M3 = HERE.parents[1] / "benchmarks/m3"
sys.path.insert(0, str(M3 / "trajectory-halo"))
import verify_halo as halo
from allocation import require, sha

replay = halo.replay
SERIES = (
    (halo.cover, ("SMT", "TMS", "MTS", "STM", "TSM", "MST"),
     "1f038f7d64d9f877590f43860e578201a83f40d68caf299c59f6a2b69384e47f"),
    (halo, ("TH", "HT", "HT", "TH", "TH", "HT"),
     "2c28fca0c1b39f5ccc385677dd4d38323ca54e7373211dfbd61fdf5a4160ca1d"),
)


def load(series):
    source, orders, receipt = series
    raw = (source.DATA / "rounds.json").read_bytes()
    require(sha(raw) == receipt, "timing records")
    archive = source.DATA / "mpich.zip"
    require(sha(archive.read_bytes()) == source.ARCHIVE, "archive")
    doc, images = replay.load(archive, "reana.json")
    cases = doc["cases"]
    ref = replay.check_files(images, cases, doc["binary"], 8, "prefix8")
    replay.history(cases["prefix8"]["ranks"], ref[:2], 0)
    programs = {key: sha((source.HERE / "case.py").read_bytes()) for key in orders[0]}
    if "S" in programs:
        programs["S"] = sha((halo.slopes.HERE / "case.py").read_bytes())
    driver = sha((source.DATA / "orders.py.txt").read_bytes())
    allocations = json.loads(raw)
    require(len(allocations) == 2, "layouts")
    for n, data in zip((4, 8), allocations, strict=True):
        job = data["job"]
        case = cases["restart8" + ("r8" if n == 8 else "")]
        require(job["case"] == case["case"] and job["case"]["source"] == source.SOURCE,
                "solver version")
        require(job["program"] == programs and job["driver"] == driver, "program hashes")
        require((job["case"]["ranks"], job["case"]["workers"]) == (n, 8//n), "layout")
        require(job["case"]["parent"] == ref[1][-1] and job["final"] == ref[-1][-1],
                "native endpoints")
        replay.history(case["ranks"], ref[2:], 2)
        trace = json.dumps([r["trace"] for r in case["ranks"]], separators=(",", ":"))
        require(sha(trace.encode()) == job["history"], "reference history")
    return allocations


def check_run(item, job, n):
    require(item["history"] == job["history"] and item["final"] == job["final"],
            "per-rank trace or final checkpoint")
    work = item["ranks"]
    require([r["rank"] for r in work] == list(range(n)), "rank sequence")
    require(all(math.isfinite(r["advance"]) and 0 < r["path"] <= r["advance"] + 1e-6
                and r["peak"] > 0 and r["received"] > 0 for r in work), "cost")
    mode = item["mode"]

    def total(field):
        return sum(r[field] for r in work)

    fits = {4: (27832, 18494), 8: (49714, 27902)}
    require(total("fits") == fits[n][int(mode != "S")], "fit count")
    visits = (158382, 52860) if mode in "TH" else (0, 0)
    require((total("broad"), total("retained")) == visits and total("proofs") == 1536,
            "trajectory checks")
    if "H" in item["order"]:
        require(all(r["indexed"] == (1536 if mode == "H" else 0) for r in work),
                "resident trajectories")
        traffic = {4: {"T": 166551932, "H": 167105900}, 8: {"T": 310624220, "H": 312005180}}
        require(total("received") == traffic[n][mode], "trajectory traffic")
    else:
        samples = (3533042, 14514311) if n == 4 else (3901925, 15879802)
        require((total("samples"), total("supplied")) == (samples if mode != "S" else (0, 0)),
                "rate samples")
    return max(r["advance"] for r in work)


def paired(orders, data):
    n = data["job"]["case"]["ranks"]
    rows = iter(data["rows"])
    rounds = []
    for trial, order in enumerate(orders, 1):
        times = {}
        for position, mode in enumerate(order, 1):
            item = next(rows, None)
            require(item is not None and
                    (item["trial"], item["position"], item["order"], item["mode"]) ==
                    (trial, position, order, mode), "execution order")
            times[mode] = check_run(item, data["job"], n)
        rounds.append(times)
    require(next(rows, None) is None, "additional trial")
    contrasts = (("S", "M"), ("M", "T"), ("S", "T")) if "S" in orders[0] else (("T", "H"),)
    for a, b in contrasts:
        changes = [100 * (t[b] / t[a] - 1) for t in rounds]
        yield (n, a, b, median(t[a] for t in rounds), median(t[b] for t in rounds),
               tuple(changes))


def observations():
    """Keep the six chronological changes for both the figure and the table."""
    used = set()
    for series in SERIES:
        for allocation in load(series):
            require(allocation["workflow"] not in used, "repeated allocation")
            used.add(allocation["workflow"])
            yield from paired(series[1], allocation)


def table():
    yield "| MPI × workers | Modes | First mode (s) | Second mode (s) | Paired change | Shorter rounds |"
    yield "| --- | --- | ---: | ---: | ---: | ---: |"
    for n, a, b, t0, t1, changes in observations():
        count = sum(d < 0 for d in changes)
        yield (f"| {n} × {8//n} | {a} → {b} | {t0:.3f} | {t1:.3f} | "
               f"{median(changes):+.1f}% | {count}/{len(changes)} |")


if __name__ == "__main__":
    print(*table(), sep="\n")
