"""Audit predeclared two-node runs and compact the per-rank Slurm logs."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from audit import pack, require, trace

TAGS = ("serial", "prefix", "restart", "forced", "direct")
COUNTERS = ("PLAN", "CLOSE", "COST", "REJECT")


def compact(folder):
    run = pack(folder)
    for name, part in run["segments"].items():
        for i, report in enumerate(part["reports"]):
            lines = (folder/f"{name}-{i}.log").read_text().splitlines()
            report["stats"] = [s for s in lines if s.partition(" ")[0] in COUNTERS]
    return run


def plans(rows, totals, window_size, offset, end, penalty):
    """Check all ranks against actual cell commits on each complete window."""
    ranks = len(rows)
    choices = []
    for w in range((end-1)//window_size+1):
        block = [p[w] for p in rows]
        total, _, peak, old, candidate, changes, busiest, moved = block[0]
        work = []
        for i, p in enumerate(block):
            require(p[:1]+p[2:] == block[0][:1]+block[0][2:], "rank decisions differ")
            work.append(p[1])
            start, stop = w*window_size-offset, (w+1)*window_size-offset
            actual = sum(totals[i][max(start, 0):stop])
            require(0 <= actual <= p[1], "partial owner count")
            if start >= 0 and stop+offset <= end:
                require(actual == p[1], "owner forecast differs from executed closes")
        require(sum(work) == total and max(work) == peak, "peak work")
        require(total == (1920 if window_size == 16 else 768), "clock weights")
        require((w == 0) == (old == 0) and old >= 0 and candidate >= 0, "warm start")
        proposed = old*ranks*100 > 115*total
        require(proposed == (candidate > 0), "15 percent trigger")
        require(0 <= busiest <= changes <= 512 and bool(changes) == bool(busiest),
                "ownership count")
        if proposed:
            accept = candidate + penalty*busiest < old
            require(peak == (candidate if accept else old), "cost guard")
            require(moved == (changes if accept else 0), "cut adoption")
            require(not accept or changes > 0, "gain without changes")
        else:
            require((not old or peak == old) and changes == moved == 0, "unnecessary recut")
        choices.append([old, candidate, peak, moved])
    return choices


def check_segment(segment, name, mode, ticks):
    ranks = segment["ranks"]
    forced, serial = name == "forced", name == "serial"
    retain = not (forced or serial)
    resume = name == "restart"
    start, stop = (2 if resume else 0), (2 if name == "prefix" else len(ticks))
    size = len(ticks)//4
    require(segment["policy"] == ("penalty" if name == "penalty" else
            "retain" if retain else "forced"), "policy")
    require(len(segment["reports"]) == ranks and math.isfinite(segment["seconds"])
            and segment["seconds"] > 0, "rank count or timing")
    pins, work, decisions, times, memory, received = set(), [], [], [], [], []
    payload, ledger = 0, []
    for rank, row in enumerate(segment["reports"]):
        steps, physical = trace(row, rank, stop-start, resume)
        require(physical == ticks[start:stop], f"{name} rank {rank} physical mismatch")
        if resume:
            require(steps[0][2:] == (0,0,0), "unnecessary resume transfer")
        ledger.append(steps)
        cpu, = row["cpus"]
        pins.add((row["node"], cpu))
        stats = {key: [] for key in COUNTERS}
        for line in row["stats"]:
            key, owner, *values = line.split()
            require(int(owner) == rank, "rank metadata")
            stats[key].append(values)
        expected = [["caps"]] if mode == "switch" and name == "direct" else []
        require(stats["REJECT"] == expected, "rank disagreement control")
        (time, rss, packets, byte_count), = stats["COST"]
        require(math.isfinite(float(time)) and float(time) > 0 and int(rss) > 0, "cost")
        require((int(packets) == 0 and int(byte_count) == 0) if serial else
                (int(packets) > 0 and int(byte_count) > 0), "packet count")
        times.append(float(time))
        memory.append(int(rss))
        received.append(int(byte_count))
        require(len(stats["CLOSE"]) == (0 if serial else stop-start), "missing close records")
        commits = []
        for j, (step, w, count) in enumerate(stats["CLOSE"]):
            require((int(step), int(w)) == (j+1, (j+start)//size) and int(count) >= 0,
                    "tick or window")
            commits.append(int(count))
        work.append(commits)
        rows = []
        for w, info in enumerate(stats["PLAN"]):
            require(len(info) == 9 and int(info[0]) == w, "plan fields or window")
            rows.append(tuple(map(int, info[1:])))
        require(len(rows) == ((stop-1)//size+1 if retain else 0), "missing plan")
        decisions.append(rows)
        if forced:
            line, = row["halo"]
            m = re.fullmatch(r"openmhd-halo rank=(\d+) stage=moving-ledger mode=sparse calls=4 "
                             r"payload_bytes=(\d+) full_bytes=(\d+) payload_seconds=[0-9.]+", line)
            require(m and int(m[1]) == rank and int(m[2]) == 176*sum(i[3] for i in steps),
                    "migration traffic")
            payload += int(m[2])
        else:
            require(not row["halo"], "unexpected migration")
    require(len(pins) == ranks and len({node for node, cpu in pins}) == min(ranks,2), "affinity")
    if not serial:
        require([sum(c) for c in zip(*work)] == [int(t[3]) for t in ticks[start:stop]],
                "global closes")
    sent = 0
    for j, column in enumerate(zip(*ledger), start+1-int(resume)):
        cells, pending, outbound, inbound, deferred = map(sum, zip(*column))
        require(cells == (0 if j%size == 0 else 512), "ledger census")
        require(outbound == inbound and deferred <= outbound <= 512
                and (outbound == 0 or forced and j%size == 2),
                "transfer timing or ownership mismatch")
        if j == 2:
            require(pending > 0, "empty pending checkpoint")
        sent += outbound
    require(payload == 176*sent, "row bytes")
    require(segment["checkpoint"] == ticks[stop-1][-1], "on-disk checkpoint")
    summary = dict(ranks=ranks, seconds=segment["seconds"], peak_kib=max(memory),
                   max_advance_seconds=max(times), migration_bytes=payload, sent=sent,
                   packet_bytes=sum(received))
    if not serial and start == 0 and stop == len(ticks):
        summary["peak_closes"] = [max(sum(row[i:i+size]) for row in work)
                                  for i in range(0, stop, size)]
    if retain:
        penalty = 2**32-1 if name == "penalty" else 0
        summary["cuts"] = plans(decisions, work, size, start, stop, penalty)
    return summary


def verify(run):
    meta = run["segments"]
    mode = run["mode"]
    require(run["problem"] in ("wave", "gas") and mode in ("mixed", "switch", "deep"), "problem")
    require(set(meta) == set(TAGS) | ({"penalty"} if mode == "switch" else set()), "segments")
    require(hashlib.sha256((HERE/"run.py").read_bytes()).hexdigest() == run["runner"], "runner")
    require(re.fullmatch("[a-f0-9]{64}", run["binary"]) and
            re.fullmatch("[a-f0-9]{40}", run["source"]), "build identity")
    small = meta["prefix"]["ranks"]
    large = meta["direct"]["ranks"]
    require(meta["serial"]["ranks"] == 1 and 2 <= small < large and
            all(meta[k]["ranks"] == large for k in set(meta)-{"serial","prefix"}), "layout")
    width = 16 if mode == "deep" else 4
    _, ticks = trace(meta["serial"]["reports"][0], 0, width*4, False)
    for j, t in enumerate(ticks, 1):
        time, tick, total, closes, faces, solves, rho, p, gcl, budget, projection, digest = t
        require(float(time) == j/(512*len(ticks)) and int(total) == 1 << 20 and
                int(tick)*width == ((j-1)%width+1)*int(total), "dyadic clock")
        require(0 <= int(closes) <= 512 and int(faces) >= 0 and int(solves) > 0 and
                all(0 < float(v) < math.inf for v in (rho, p)) and 0 <= float(gcl) <= 1e-12
                and 0 <= float(budget) <= 1e-10 and 0 <= float(projection) <= 1e-9 and
                re.fullmatch("[0-9a-f]{64}", digest), "physical gate")
    result = {k: check_segment(v, k, mode, ticks) for k, v in meta.items()}
    cuts = result["direct"]["cuts"]
    require(result["restart"]["cuts"][1:] == cuts[1:], "restart ownership history")
    for window in (1, 2, 3):
        if window != 2 or mode != "switch":
            require(cuts[window][0] == cuts[window-1][2], "lost prior ownership")
    if mode == "switch":
        require(cuts[2][3] > 0 and result["penalty"]["cuts"][2][:2] == cuts[2][:2]
                and result["penalty"]["cuts"][2][3] == 0, "missing accepted or blocked cut")
        require(result["penalty"]["peak_closes"][2] == cuts[2][0], "prior load on reversed clocks")
    return dict(job=run["job"], problem=run["problem"], mode=mode, ticks=len(ticks),
                max_gcl=max(float(t[8]) for t in ticks), max_budget=max(float(t[9]) for t in ticks),
                max_projection=max(float(t[10]) for t in ticks), segments=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--pack", type=Path)
    args = parser.parse_args()
    for path in args.paths:
        run = compact(path) if args.pack else json.loads(gzip.decompress(path.read_bytes()))
        result = verify(run)
        if args.pack:
            args.pack.mkdir(exist_ok=True, parents=True)
            data = json.dumps(run, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()
            (args.pack/f'{run["job"]}.json.gz').write_bytes(gzip.compress(data, mtime=0))
        print(json.dumps(result, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
