"""Verify the supported moving-geometry comparisons and replay their payloads."""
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
from audit import require, trace
from halo.verify import halos, placements, segment, stats
from projection.assembly.analyze import pack as assembly_pack, placement, read, reference

SOURCE = "c828e21ce1faf8c756650984d48cdb7c69931b55"
INDEX = "01ed47d68a0815dbbac0e0a35d5968c3323b7f2e"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pack(folder):
    run = assembly_pack(folder)
    for name, part in run["runs"].items():
        for rank, record in enumerate(part["reports"]):
            raw = (folder/f"{name}-{rank}.log").read_text().splitlines()
            record["clip"] = [s for s in raw if s.startswith("CLIP ")]
    return run


def inspect(part, name, problem, ticks, ledger, width, n, nf):
    start = 2 if name == "restart" else 0
    stop = 2 if name == "prefix" else len(ticks)
    ranks = part["ranks"]
    active = part["clipped"] and problem == "irregular"
    require(0 < part["seconds"] < math.inf and part["checkpoint"] == ticks[stop-1][-1],
            "wall time or native checkpoint")
    clocks, plans, commits, peak, advance, geometry, support = [], [], [], [], [], [], []
    census, traffic, total, tasks, opening = [], [], 0, [], []
    for r, record in enumerate(part["reports"]):
        steps, physical = trace(record, r, stop-start, bool(start))
        require(physical == ticks[start:stop], "serial divergence")
        clocks.append(steps)
        raw = stats(record, r)
        (elapsed, rss, work, received), = raw["COST"]
        require(elapsed <= part["seconds"] and work > 0 and not raw["MOVE"], "clock or migration")
        advance.append(elapsed)
        peak.append(rss)
        total += received
        plans.append(raw["PLAN"])
        commits.append([row[2] for row in raw["CLOSE"]])
        require(len(raw["PLAN"]) == (stop-1)//width+1, "window count")
        (cost,), = raw["OPEN"]
        require(start or cost == 0, "unexpected startup cost")
        geo = tess = assigned = setup = 0
        local, routes = [], []
        events = steps[1:] if start else steps
        grouped = zip(events, raw["CLOSE"], raw["ROUTE"], raw["WRITE"],
                      record["phase"], record["clip"], strict=True)
        for k, (state, close, route, writer, phase, line) in enumerate(grouped, 1):
            t = start+k
            require(close[:2] == (k, (t-1)//width) and writer[0] == route[0] == k
                    and route[2] == nf and not any(state[2:]), "owner clock or transfer")
            label, *fields = phase.split()
            require(label == "PHASE" and list(map(int, fields[:4])) == [r, k, part["threads"], n],
                    "rank or team")
            label, owner, step, here, cells, candidates, kept, size, seconds = line.split()
            require((label, int(owner), int(step)) == ("CLIP", r, k), "certificate order")
            counts = tuple(map(int, (cells, candidates, kept, size)))
            here = int(here)
            if active:
                # The small Lloyd case has 27 periodic images for every
                # peer, omitting only the zero self image.
                want = state[0] if t % width else close[2]
                require(here == want and counts[:2] == (n, n*(27*n-1))
                        and 6*n <= counts[2] < counts[1] and counts[3] > 0, "clip task or plane count")
            else:
                require(here == 0 and counts == (0, 0, 0, 0), "spurious clipping")
            require(len(fields) == 11 and all(re.fullmatch(r"[0-9]+\.[0-9]{9}", v)
                                              for v in [seconds, *fields[6:]]),
                    "phase time")
            setup += int(fields[6].replace(".", ""))
            a, b = (int(v.replace(".", "")) for v in (seconds, fields[7]))
            require(0 < a <= b, "tessellation time")
            tess += a
            geo += b
            assigned += here
            local.append((here, counts))
            routes.append(route[-2])
            cost += route[-2]+route[-1]+writer[-1]
        require(cost == received and (setup+geo)/1e9 <= elapsed+1e-6, "payload or geometry total")
        opening.append(setup)
        geometry.append(geo)
        support.append(tess)
        census.append(local)
        traffic.append(routes)
        tasks.append(assigned)
    for t, states in enumerate(zip(*clocks, strict=True), 1 if start else 0):
        require(tuple(map(sum, zip(*states, strict=True))) == ledger[t], "pending ledger")
    cuts = placements(plans, commits, start, stop, width, n)
    packets = []
    inventory = []
    for t, group in enumerate(zip(*census, strict=True), start):
        common = group[0][1]
        require(all(entry == common for _, entry in group) and sum(here for here, _ in group) == common[0],
                "rank clip disagreement")
        require(sum(c[t-start] for c in commits) == int(ticks[t][3]), "global cell closes")
        inventory.append(common)
        # One message per rank and one ordinal, flag and byte count per
        # certificate. Every sender delivers to all other ranks.
        packets.append((ranks-1)*(8*ranks+17*n+common[3]) if active else 0)
    volume = [sum(step) for step in zip(*traffic, strict=True)]
    return dict(seconds=part["seconds"], advance_seconds=max(advance), geometry_seconds=max(geometry)/1e9,
                opening_seconds=max(opening)/1e9, tessellation_seconds=max(support)/1e9,
                peak_kib=max(peak), local_tasks=tasks,
                candidate_planes=sum(d[1] for d in inventory), retained_planes=sum(d[2] for d in inventory),
                certificate_bytes=sum(packets), advance_bytes=sum(volume), total_bytes=total, cuts=cuts,
                steps=volume, packets=packets)


def match(baseline, trial, original, clipped):
    for rank, (before, after) in enumerate(zip(baseline["reports"], trial["reports"], strict=True)):
        for field in ("trace", "matrix", "predict", "field", "screen"):
            require(before[field] == after[field], f"changed {field}")
        require(halos(before, rank) == halos(after, rank), "changed halo")
        a, b = stats(before, rank), stats(after, rank)
        require(all(a[key] == b[key] for key in ("PLAN", "CLOSE", "OPEN", "MOVE", "WRITE")),
                "changed placement or output")
        for x, y in zip(a["ROUTE"], b["ROUTE"], strict=True):
            require(x[:-2]+x[-1:] == y[:-2]+y[-1:], "changed face work")
        require(b["COST"][0][2] - a["COST"][0][2] == clipped["local_tasks"][rank],
                "rank producer work")
    for x, y, extra in zip(original["steps"], clipped["steps"], clipped["packets"], strict=True):
        require(y == x+extra, "unexplained advance bytes")
    require(clipped["total_bytes"] == original["total_bytes"]+clipped["certificate_bytes"],
            "unexplained measured payload")



def verify(runs):
    phases = ("wave", "gas", "serial", "assembly", "clip", "prefix", "restart")
    require(set(runs) == set(phases), "missing job")
    binary = runs["serial"]["binary"]
    require(re.fullmatch("[0-9a-f]{64}", binary), "driver digest")
    require(runs["restart"]["prefix"] == runs["prefix"]["job"], "wrong restart input")
    results = {}
    seen = set()
    for phase in phases:
        run = runs[phase]
        problem = phase if phase in ("gas", "wave") else "irregular"
        require(run["source"] == SOURCE and run["phase"] == phase and run["problem"] == problem
                and run["runner"] == sha(HERE/"run.py") and run["binary"] == binary
                and run["toolchain"] == runs["serial"]["toolchain"] and run["job"] not in seen,
                "wrong source or problem")
        seen.add(run["job"])
        assigned = placement(run)
        schedule = [phase] if problem == "irregular" else ["serial", "assembly", "clip"]
        require(list(run["runs"]) == schedule, "wrong case sequence")
        ref = (runs["serial"] if problem == "irregular" else run)["runs"]["serial"]
        args = reference(ref, problem, 64 if problem == "irregular" else 512)
        rows = results[phase] = {}
        for name, part in run["runs"].items():
            serial = name == "serial"
            want = (1, 1) if serial else (2, 1) if name == "prefix" else (4, 2)
            require((part["ranks"], part["threads"]) == want and len(part["reports"]) == want[0]
                    and part["policy"] == ("forced" if serial else "assembly")
                    and part["clipped"] == (name not in ("serial", "assembly")), "rank setup")
            mask = set()
            for row in part["reports"]:
                pins = {(row["node"], cpu) for cpu in row["cpus"]}
                require(len(pins) == len(row["cpus"]) == want[1] and not mask & pins
                        and pins <= assigned, "worker placement")
                mask.update(pins)
            if serial:
                rows[name] = segment(part, name, "forced", *args)
            else:
                require(mask == assigned and len({n for n, cpu in mask}) == 2, "node assignment")
                rows[name] = inspect(part, name, problem, *args)
    for problem in ("wave", "gas", "irregular"):
        a, b = ("assembly", "clip") if problem == "irregular" else (problem, problem)
        match(runs[a]["runs"]["assembly"], runs[b]["runs"]["clip"],
              results[a]["assembly"], results[b]["clip"])
    full = results["clip"]["clip"]
    suffix = results["restart"]["restart"]
    require(full["cuts"] == suffix["cuts"] and full["steps"][2:] == suffix["steps"]
            and full["packets"][2:] == suffix["packets"], "restart work differs")
    for result in results.values():
        for row in result.values():
            if "packets" in row:
                del row["steps"], row["packets"]
    return results


def indexed(data):
    require(data["source"] == INDEX and re.fullmatch("[0-9a-f]{64}", data["binary"]), "index source")
    fingerprint = None
    results = {}
    for mode, ranks in (("serial", 1), ("mpi", 4)):
        run = data[mode]
        mask = set()
        tasks, costs, payload = [], [], 0
        common = set()
        require(len(run["rows"]) == ranks, "indexed rank count")
        for r, record in enumerate(run["rows"]):
            pins = {(record["node"], c) for c in record["cpus"]}
            require(len(pins) == (1 if ranks == 1 else 2) and not pins & mask, "indexed affinity")
            mask.update(pins)
            tag, rank, here, cells, faces, work, contacts, planes, kept, size, traffic, closure, time, sha256 = (
                record["line"].split()
            )
            state = (cells, faces, work, contacts, closure, sha256)
            if fingerprint is None:
                fingerprint = state
            require(tag == "INDEX" and int(rank) == r and state == fingerprint and int(cells) == 576
                    and int(faces) > 0 and int(work) > 0 and int(contacts) >= 0
                    and 0 <= float(closure) <= 1e-10 and re.fullmatch("[0-9a-f]{64}", sha256),
                    "indexed geometry mismatch")
            require(int(here) > 0 and 0 < float(time) < math.inf and int(traffic) >= 0, "indexed cost")
            tasks.append(int(here))
            costs.append(float(time))
            payload += int(traffic)
            common.add((int(planes), int(kept), int(size)))
        require(sum(tasks) == 576 and len(common) == 1 and len({n for n, cpu in mask}) == min(ranks, 2),
                "indexed task coverage")
        (planes, kept, size), = common
        if ranks == 1:
            require(planes == kept == size == payload == 0, "serial traffic")
        else:
            require(planes > kept > 0 and size > 0 and
                    payload == (ranks-1)*(size+576*17+2*8*ranks), "indexed packet traffic")
        results[mode] = dict(tasks=tasks, seconds=max(costs), payload=payload,
                             candidate_planes=planes, retained_planes=kept)
    return results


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
    require(len(runs) == 7, "unexpected run count")
    result = verify({r["phase"]: r for r in runs})
    print(json.dumps(result, allow_nan=False, sort_keys=True))


if __name__ == "__main__":
    main()
