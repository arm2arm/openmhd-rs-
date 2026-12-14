"""Replay the cell-owner forecasts against the actual magnetic and gas work."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from audit import require, trace
from halo.verify import placements, segment, stats
from projection.assembly.analyze import pack, placement, read, reference
from projection.metric.analyze import summarize as base_summary
from projection.verify import rounds


SOURCE = "d7c327fa87331fea1ead95eddc852338755db625"
DRIVER = "6dce44b26455bced373186974a171da78b35bc3cd80f3b7c74ca16a85407ac1a"


def schedule(phase, ranks):
    if phase == "measure":
        modes = ("assembly", "work")
        return {f"{m}{i}": (m, ranks, 16//ranks) for i in range(4)
                for m in (modes if i % 2 == 0 else modes[::-1])}
    cases = {"serial": ("forced", 1, 1)}
    if phase != "serial":
        cases.update(assembly=("assembly", 8, 2), work=("work", 8, 2),
                     prefix=("work", 4, 2), restart=("work", 8, 2))
    return cases


def peak_ratio(loads):
    return max(loads)*len(loads)/sum(loads)


def window_loads(plans, commits, rows, entries, cuts, width, n, wave, charged):
    # Rows include both derivative and field predictions, never the replicated endpoint.
    windows = []
    previous = None
    for w, (old, _, _, moved) in enumerate(cuts):
        span = slice(w*width, (w+1)*width)
        counts, work, stored, owned = [], [], [], []
        for p, c, r, e in zip(plans, commits, rows, entries, strict=True):
            cells = r[span][0]//2
            require(r[span] == [2*cells]*(width-1)+[0] and
                    c[span] == [0, c[span][1], 0, cells] and c[span][1] <= cells,
                    "inconsistent local bin schedule")
            owned.append(cells)
            counts.append(sum(c[span]))
            work.append(counts[-1]+sum(r[span]))
            stored.append(sum(e[span]))
            require(p[w][2] == (work[-1] if charged else counts[-1]), "local forecast")
        require(sum(owned) == n and sum(counts)*2 == 3*n and sum(work)*2 == 15*n,
                "global work forecast")
        if previous is not None:
            # At the switch only the fast half changes. The counts on
            # the previous assignment are old_slow*2 + old_fast.
            cells, before = previous
            expected = [3*m-k for m, k in zip(cells, before, strict=True)] if wave and w == 2 else before
            loads = [c+(6*m if charged else 0) for c, m in zip(expected, cells, strict=True)]
            require(max(loads) == old, "incorrect peak before partitioning")
            require(moved or (cells == owned and counts == expected), "unreported owner change")
        previous = owned, counts
        windows.append(dict(commit_ratio=peak_ratio(counts), work_ratio=peak_ratio(work),
                            entry_ratio=peak_ratio(stored), peak_commits=max(counts),
                            peak_work=max(work), peak_entries=max(stored)))
    return windows


def measure(part, name, problem, ticks, ledger, width, n, _nf):
    start, stop = 2 if name == "restart" else 0, 2 if name == "prefix" else len(ticks)
    ranks = part["ranks"]
    charged = part["policy"] == "work"
    plans, commits, rows, entries, steps, timing, memory = [], [], [], [], [], [], []
    total = advance = 0
    require(0 < part["seconds"] < math.inf and part["checkpoint"] == ticks[stop-1][-1],
            "elapsed time or checkpoint")
    for r, report in enumerate(part["reports"]):
        local, physical = trace(report, r, stop-start, bool(start))
        require(physical == ticks[start:stop], "serial divergence")
        steps.append(local)
        stat = stats(report, r)
        (elapsed, rss, jobs, received), = stat["COST"]
        (initial,), = stat["OPEN"]
        require(elapsed <= part["seconds"] and jobs > 0 and not stat["MOVE"]
                and bool(initial) == (bool(start) and r == 0), "unexpected migration or timing")
        timing.append(elapsed)
        memory.append(rss)
        total += received
        plans.append(stat["PLAN"])
        require(len(plans[-1]) == (stop-1)//width+1, "window count")
        commits.append([])
        rows.append([])
        entries.append([])
        screen = rounds(report, r, start, stop, width, n, ranks)
        cost = initial
        events = local[1:] if start else local
        log = zip(events, stat["CLOSE"], stat["ROUTE"], stat["WRITE"],
                  report["phase"], report["matrix"], strict=True)
        for k, (state, close, route, write, phase, matrix) in enumerate(log, 1):
            t = start+k
            mixed = t % width != 0
            require(close[:2] == (k, (t-1)//width) and route[0] == write[0] == k
                    and close[2] <= n and not any(state[2:]), "owner clock or transfer")
            advance += route[-2]
            cost += route[-2]+route[-1]+write[-1]
            commits[-1].append(close[2])
            label, *values = phase.split()
            want = state[0] if mixed else n
            require(label == "PHASE" and tuple(map(int, values[:6])) ==
                    (r, k, part["threads"], n, want, want), "magnetic prediction rows")
            if mixed:
                require(want == screen[k]["screen-row"][2], "projection ownership")
            rows[-1].append(sum(map(int, values[4:6])) if mixed else 0)
            label, *values = matrix.split()
            rank, step, partial, nr, nc, fits = map(int, values)
            # Both regular 8³ and 16³ fixtures have 63 quadratic entries
            # per row and per column. Irregular meshes need their own census.
            require(label == "MATRIX" and (rank, step, partial) == (r, k, int(mixed))
                    and nr == nc == 63*want, "quadratic stencil extent")
            require((0 < fits <= n if mixed else fits == n) if problem == "wave" else fits == 0,
                    "gas fits")
            entries[-1].append(nr+nc if mixed else 0)
        require(cost == received, "total traffic")
    for t, state in enumerate(zip(*steps, strict=True), 1 if start else 0):
        require(tuple(map(sum, zip(*state, strict=True))) == ledger[t], "serial ledger")
    for t, count in enumerate(zip(*commits, strict=True), start):
        require(sum(count) == int(ticks[t][3]), "global cell closes")
    units = [[c+(p if charged else 0) for c, p in zip(cs, ps, strict=True)]
             for cs, ps in zip(commits, rows, strict=True)]
    cuts = placements(plans, units, start, stop, width, n)
    result = dict(ranks=ranks, cuts=cuts, seconds=part["seconds"], peak_kib=max(memory),
                  max_advance_seconds=max(timing), total_bytes=total, advance_bytes=advance)
    if start == 0 and stop == len(ticks):
        result["windows"] = window_loads(plans, commits, rows, entries, cuts, width, n,
                                         problem == "wave", charged)
    return result


def verify(run, serial=None):
    phase, side, problem = run["phase"], run["side"], run["problem"]
    require(phase in ("wave", "gas", "serial", "measure")
            and problem == ("wave" if phase in ("serial", "measure") else phase)
            and side == (16 if phase in ("serial", "measure") else 8),
            "fixture")
    require(run["runner"] == hashlib.sha256((HERE/"run.py").read_bytes()).hexdigest() and
            run["source"] == SOURCE and run["binary"] == DRIVER, "runner, source or binary")
    assigned = placement(run)
    parts = run["runs"]
    if phase == "measure":
        require(serial["phase"] == "serial" and serial["job"] == run["reference"] and
                all(serial[k] == run[k] for k in ("side", "runner", "source", "binary", "toolchain")),
                "serial reference")
        ranks = parts["assembly0"]["ranks"]
        require(ranks in (4, 8), "rank count")
        ref = serial["runs"]["serial"]
    else:
        ranks = 1
        ref = parts["serial"]
    args = reference(ref, problem, side**3)
    expected = schedule(phase, ranks)
    require(list(parts) == list(expected) and
            {k: (v["policy"], v["ranks"], v["threads"]) for k, v in parts.items()} == expected,
            "comparison matrix or order")
    result = {}
    for key, part in parts.items():
        require(len(part["reports"]) == part["ranks"], "rank count")
        pins = set()
        for row in part["reports"]:
            mask = {(row["node"], cpu) for cpu in row["cpus"]}
            require(len(mask) == len(row["cpus"]) == part["threads"] and mask <= assigned and
                    not mask & pins, "CPU placement")
            pins.update(mask)
        if key == "serial":
            fields = ("phase", "field", "screen", "predict", "vectors", "matrix")
            require(not any(part["reports"][0][k] for k in fields), "MPI in serial")
            result[key] = segment(part, key, "forced", *args)
            continue
        if key != "prefix":
            require(pins == assigned, "unused CPUs")
        result[key] = measure(part, key, problem, *args)
    if phase in ("gas", "wave"):
        # A four-rank prefix is redistributed onto the eight-rank layout.
        # All windows, including the partially elapsed one, must have
        # precisely the same forecasts as uninterrupted eight-rank work.
        for r, (base, resumed) in enumerate(zip(parts["work"]["reports"],
                                               parts["restart"]["reports"], strict=True)):
            x, y = stats(base, r), stats(resumed, r)
            require(x["PLAN"] == y["PLAN"] and [v[2] for v in x["CLOSE"][2:]] ==
                    [v[2] for v in y["CLOSE"]], "restart forecast")
    return result


def summarize(run, results):
    summary = base_summary(run, results)
    for name in ("work", "assembly"):
        if name in summary:
            windows = [v["windows"] for k, v in results.items() if k.startswith(name)]
            require(all(w == windows[0] for w in windows), "variable work distribution")
            summary[name]["windows"] = windows[0]
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--pack", nargs="+", type=Path)
    options = parser.parse_args()
    if options.pack:
        options.data.mkdir(exist_ok=True, parents=True)
        for folder in options.pack:
            run = pack(folder)
            body = json.dumps(run, separators=(",", ":"), allow_nan=False).encode()
            (options.data / f"{run['job']}.json.gz").write_bytes(gzip.compress(body, mtime=0))
    runs = [read(f) for f in sorted(options.data.glob("*.json.gz"))]
    serial = next((r for r in runs if r["phase"] == "serial"), None)
    for run in runs:
        result = verify(run, serial)
        print(json.dumps(dict(job=run["job"], summary=summarize(run, result)), allow_nan=False))


if __name__ == "__main__":
    main()
