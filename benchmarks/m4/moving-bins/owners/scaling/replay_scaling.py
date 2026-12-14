"""Audit rank work and scientific identity before reducing the Slurm timings."""
import argparse
import json
import math
from pathlib import Path
import re
from statistics import median
import sys

from run import LAYOUTS, TRIALS, require, sha

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(HERE.parent))
from geometry.opening.analyze_opening import nanoseconds, pack as opening_pack, summarize
from geometry.replay import placement, read, reference, segment, stats

SOURCE = "92d54e5f1a337f042aeb681260e6aee6bf17b114"
DEFAULT = ROOT / "tests/reference/m3_moving_owners" / SOURCE[:10]
FIELDS = ("CPU", "DIVB", "SCALE", "OUTPUT", "FILE")
TIMES = ("advance", "flux", "induction", "exchange", "checkpoint", "diagnostics",
         "write", "opening", "geometry", "prediction", "rates", "correction")


def pack(folder):
    run = opening_pack(folder)
    for name, part in run["runs"].items():
        for r, record in enumerate(part["reports"]):
            raw = (folder/f"{name}-{r}.log").read_text().splitlines()
            for key in FIELDS:
                record[key] = [s for s in raw if s.startswith(key+" ")]
    return run


def divergence(row, rank, n):
    require(len(row["DIVB"]) == 4, "missing synchronized state")
    records = []
    for k, line in enumerate(row["DIVB"], 1):
        words = line.split()
        require(len(words) == 15 and words[:3] == ["DIVB", str(rank), str(4*k)] and
                float(words[3]) == k/2048 and int(words[4]) == n and
                re.fullmatch("[0-9a-f]{64}", words[-1]), "divergence identity")
        for i in (5, 8, 11):
            peak, rms, integral = map(float, words[i:i+3])
            require(0 <= rms <= peak*(1+1e-12) and math.isfinite(peak) and
                    abs(integral) <= peak*(1+1e-12), "nonfinite or inconsistent divergence")
        records.append(words[2:])
    return records


def timings(row, rank, serial, wall):
    cpuline, = row["CPU"]
    key, index, cpu = cpuline.split(" ", 2)
    require((key, index) == ("CPU", str(rank)) and cpu.strip(), "CPU model")
    fileline, = row["FILE"]
    key, index, writer, value = fileline.split()
    write = int(value)
    require((key, index, writer) == ("FILE", str(rank), "0") and
            (write > 0 if rank == 0 else write == 0), "endpoint writer")
    require(len(row["SCALE"]) == len(row["OUTPUT"]) == 16 and
            len(row["phase"]) == (0 if serial else 16), "incomplete timers")
    result = dict.fromkeys(TIMES, 0)
    result["write"] = write
    for k, (a, b) in enumerate(zip(row["SCALE"], row["OUTPUT"], strict=True), 1):
        a, b = a.split(), b.split()
        require(a[:3] == ["SCALE", str(rank), str(k)] and len(a) == 7
                and b[:3] == ["OUTPUT", str(rank), str(k)] and len(b) == 5, "phase identity")
        elapsed, flux, induction = map(int, a[3:6])
        exchange = nanoseconds(a[6])
        prepare, diagnostic = map(int, b[3:])
        require(elapsed > 0 and prepare >= 0 and 0 <= exchange <= elapsed and
                (diagnostic == 0 if k % 4 else diagnostic > 0), "time or diagnostic coverage")
        if serial:
            require(flux == induction == exchange == 0, "serial MPI timers")
            phases = [0]*5
        else:
            phases = list(map(nanoseconds, row["phase"][k-1].split()[7:]))
            require(sum(phases) <= elapsed and flux > 0 and induction > 0
                    and flux+induction <= phases[3] and phases[1] > 0
                    and (phases[4] > 0) == bool(k % 4), "phase time budget")
        sample = [elapsed, flux, induction, exchange, prepare, diagnostic, 0, *phases]
        for label, amount in zip(TIMES, sample, strict=True):
            result[label] += amount
    (cost, rss, _, received), = stats(row, rank)["COST"]
    require(round(cost*1e9) == result["advance"] and
            sum(result[f] for f in ("advance", "checkpoint", "diagnostics", "write")) <= wall*1e9
            and result["checkpoint"] > 0 and (serial or result["exchange"] > 0), "rank timing budget")
    result["potential"] = result["induction"] + result["correction"]
    return cpu, dict(result, peak_kib=rss, received=received)


def layout(run):
    first = next(iter(run["runs"].values()))
    return run["side"], first["ranks"], first["threads"]


def label(side, ranks, workers):
    return f"{side}-{ranks}x{workers}"


def trial(part, tag, team, assigned, ref, expected):
    side, ranks, workers = team
    serial = ranks == 1
    n = side**3
    require(len(part["reports"]) == part["ranks"] == ranks and part["threads"] == workers and
            part["policy"] == ("forced" if serial else "assembly") and
            part["clipped"] is (not serial) and part["opening"] is (not serial), "configuration")
    times = []
    models = set()
    pins = set()
    for rank, record in enumerate(part["reports"]):
        mask = {(record["node"], cpu) for cpu in record["cpus"]}
        require(len(mask) == len(record["cpus"]) == workers and mask <= assigned and
                not mask & pins, "wrong or overlapping CPUs")
        pins.update(mask)
        require(divergence(record, rank, n) == expected, "divergence differs from serial")
        cpu, values = timings(record, rank, serial, part["seconds"])
        models.add(cpu)
        times.append(values)
    require(pins == assigned and len(models) == 1 and
            len({node for node, cpu in pins}) == (1 if serial else 2), "placement or CPU model")
    if serial:
        segment(part, tag, "forced", *ref)
        traffic, cuts = 0, []
    else:
        replay = summarize(part, tag, "wave", *ref)
        traffic, cuts = replay["advance_bytes"], replay["cuts"]
        require([i for i, cut in enumerate(cuts) if cut[-1]] == [2], "switch or recut time")
        require(replay["total_bytes"] == sum(t["received"] for t in times), "payload")
    return dict(cpu=models.pop(), wall_seconds=part["seconds"], advance_bytes=traffic, cuts=cuts,
                maxima={k: max(t[k] for t in times) for k in times[0]})


def validate(run, serial):
    team = layout(run)
    side, ranks, workers = team
    is_ref = ranks == 1
    require(side in LAYOUTS and (workers == 1 if is_ref else (ranks, workers) in LAYOUTS[side]),
            "unregistered configuration")
    require(run["source"] == SOURCE and run["runner"] == sha(HERE/"run.py") and
            run["affinity"] == sha(ROOT/"benchmarks/cosmology/planar-gas/slurm/affinity.py") and
            re.fullmatch("[0-9a-f]{64}", run["binary"]), "source or runner identity")
    require(all(run[k] == serial[k] for k in ("side", "binary", "source", "toolchain")) and
            (run is serial if is_ref else run["reference"] == serial["job"]), "wrong serial run")
    tags = ["serial"] if is_ref else [f"trial{i}" for i in range(TRIALS)]
    require(list(run["runs"]) == tags, "missing or extra trial")
    assigned = placement(run)
    ref = serial["runs"]["serial"]
    args = reference(ref, "wave", side**3)
    expected = divergence(ref["reports"][0], 0, side**3)
    trials = [trial(run["runs"][tag], tag, team, assigned, args, expected) for tag in tags]
    require(all(all(t[k] == trials[0][k] for k in ("cpu", "advance_bytes", "cuts"))
                for t in trials), "non-reproducible layout")
    times = [t["maxima"]["advance"] for t in trials]
    result = dict(job=run["job"], side=side, ranks=ranks, workers=workers, cpu=trials[0]["cpu"],
                  advance_bytes=trials[0]["advance_bytes"], cuts=trials[0]["cuts"],
                  checkpoint=ref["checkpoint"], peak_kib=max(t["maxima"]["peak_kib"] for t in trials),
                  wall_seconds=median(t["wall_seconds"] for t in trials),
                  advance_range_ns=[min(times), max(times)],
                  median_ns={k: median(t["maxima"][k] for t in trials)
                             for k in (*TIMES, "potential")})
    if is_ref:
        result["divergence"] = expected
        result["minima"] = [min(float(row[k]) for row in args[0]) for k in (6, 7)]
        result["max_errors"] = [max(float(row[k]) for row in args[0]) for k in (8, 9, 10)]
    return result


def verify(runs):
    matrix = {(side, r, w) for side, pairs in LAYOUTS.items() for r, w in [(1, 1), *pairs]}
    jobs = {layout(r): r for r in runs}
    require(set(jobs) == matrix and len(runs) == len(matrix) == len({r["job"] for r in runs}),
            "duplicate or missing Slurm run")
    require(len({r["binary"] for r in runs}) == 1 and len({tuple(r["toolchain"]) for r in runs}) == 1,
            "mixed builds")
    result = {label(*team): validate(jobs[team], jobs[team[0], 1, 1]) for team in sorted(jobs)}
    require(len({v["cpu"] for v in result.values()}) == 1, "CPU model changed")
    for side in LAYOUTS:
        # The number of threads must not alter a decision made with
        # identical ranks, cell ordering and timestep bins.
        choices = {}
        for r, t in LAYOUTS[side]:
            cuts = result[label(side, r, t)]["cuts"]
            require(choices.setdefault(r, cuts) == cuts, "thread-dependent cut")
    return result


def load_runs(data):
    return [read(path) for path in sorted(data.glob("*.json.gz"))]


def checked(data):
    meta = json.loads((data/"checks.json").read_bytes())
    require(meta["source"] == SOURCE and meta["hashes"] ==
            {p.name: sha(p) for p in sorted(data.glob("*.json.gz"))}, "modified archive")
    for name, digest in meta["tools"].items():
        require(sha(ROOT/name) == digest, f"changed analysis source {name}")
    runs = load_runs(data)
    require(all(run["binary"] == meta["binary"] and run["toolchain"] == meta["toolchain"]
                for run in runs), "toolchain or driver")
    values = verify(runs)
    require(values == meta["results"], "different scaling results")
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, nargs="?", default=DEFAULT)
    args = parser.parse_args()
    print(json.dumps(checked(args.data), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
