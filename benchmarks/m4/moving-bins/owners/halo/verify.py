"""Verify the complete serial trace, both routes and byte accounting."""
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

POLICIES = dict(serial="forced", prefix="route", restart="route", forced="route-force",
                baseline="baseline", direct="route")
WRITERS = dict(serial="forced", prefix="writer", restart="writer", classic="writer-base",
               writer="writer", baseline="baseline", direct="route")
# The original launcher at ec62e1dc0f predates --writer.
LEGACY = "bda353217932604f69c52817155ed704311d30151b5bee5e40f6a6fac24321b5"
FIELDS = ("ROUTE", "MOVE", "OPEN", "WRITE", "CLOSE", "PLAN", "COST")


def compact(folder):
    run = pack(folder)
    for name, part in run["segments"].items():
        for i, row in enumerate(part["reports"]):
            lines = (folder/f"{name}-{i}.log").read_text().splitlines()
            row["stats"] = [s for s in lines if s.partition(" ")[0] in FIELDS]
    return run


def stats(row, rank):
    result = {key: [] for key in FIELDS}
    for line in row["stats"]:
        key, index, *values = line.split()
        require(int(index) == rank and key in result, "statistics rank")
        if key == "COST":
            elapsed, memory, jobs, received = values
            require(0 < float(elapsed) < math.inf and int(memory) > 0, "time or RSS")
            result[key].append((float(elapsed), int(memory), int(jobs), int(received)))
        else:
            values = tuple(map(int, values))
            require(min(values) >= 0, "negative counter")
            result[key].append(values)
    return result


def halos(row, rank):
    out = {}
    for line in row["halo"]:
        fields = dict(x.split("=") for x in line.split()[1:])
        key = fields["stage"]
        require(key not in out and fields["mode"] == "sparse" and int(fields["rank"]) == rank,
                "halo data")
        require(0 <= float(fields["payload_seconds"]) < math.inf, "halo timing")
        out[key] = tuple(int(fields[k]) for k in ("calls", "payload_bytes", "full_bytes"))
    return out


def write_bytes(cells, faces):
    return cells*176+faces*304


def placements(plans, closes, start, stop, width, n):
    """Check the 15 percent example policy and predicted commit counts."""
    decisions = []
    for w, rows in enumerate(zip(*plans, strict=True)):
        index, total, _, peak, old, trial, changed, busiest, moved = rows[0]
        require(w == index and (old == 0) == (w == 0), "placement window")
        lo, hi = w*width-start, (w+1)*width-start
        loads = []
        for plan, actual in zip(rows, closes, strict=True):
            require(plan[:2]+plan[3:] == rows[0][:2]+rows[0][3:], "rank decisions differ")
            loads.append(plan[2])
            count = sum(actual[max(0, lo):hi])
            require(count <= plan[2] and (lo < 0 or hi+start > stop or count == plan[2]),
                    "commit forecast")
        require(total == sum(loads) and peak == max(loads) and 0 <= busiest <= changed <= n,
                "load totals")
        require((old*len(rows)*100 > 115*total) == bool(trial), "15 percent trigger")
        accept = 0 < trial < old
        require((not old or peak == (trial if accept else old)) and
                (trial or not changed) and bool(changed) == bool(busiest) and
                (not accept or changed) and moved == (changed if accept else 0), "cut decision")
        decisions.append([old, trial, peak, moved])
    return decisions


def segment(case, name, policy, ticks, serial_ledger, width, n, nf):
    serial, forced, resumed = name == "serial", name == "forced", name == "restart"
    sparse = policy in ("route", "route-force", "writer")
    writer = policy in ("writer", "writer-base")
    a, b = 2 if resumed else 0, 2 if name == "prefix" else len(ticks)
    ranks = case["ranks"]
    require(len(case["reports"]) == ranks and case["policy"] == policy, "case setup")
    require(case["checkpoint"] == ticks[b-1][-1] and 0 < case["seconds"] < math.inf,
            "checkpoint or timing")
    expected = {"moving-face"} if sparse else set()
    if forced:
        expected.update(["moving-ledger", "moving-history"])
    if writer:
        expected.add("output-cells")
        if sparse:
            expected.add("output-faces")
    pins, times, memory, ledgers, traffic, closes = set(), [], [], [], [], []
    plans, opening = [], []
    total = startup = migration = extra = hashes = 0
    peak = 0
    for rank, row in enumerate(case["reports"]):
        cpu, = row["cpus"]
        pins.add((row["node"], cpu))
        steps, physical = trace(row, rank, b-a, resumed)
        require(physical == ticks[a:b], "diverged from serial")
        if resumed:
            opening.append(steps.pop(0))
            require(opening[-1][2:] == (0, 0, 0), "unexpected restart migration")
        ledgers.append(steps)
        h, s = halos(row, rank), stats(row, rank)
        require(set(h) == expected, "missing or extra halo")
        (time, rss, jobs, received), = s["COST"]
        times.append(time)
        memory.append(rss)
        if serial:
            require(jobs == received == 0 and not any(s[k] for k in FIELDS[:-1]), "serial MPI work")
            continue
        require(jobs > 0 and len(s["ROUTE"]) == len(s["CLOSE"]) == b-a, "tick count")
        (initial,), = s["OPEN"]
        require(resumed or initial == 0, "opening bytes")
        startup += initial
        moves = s["MOVE"]
        require([v[0] for v in moves] == ([2+i*width for i in range(4)] if forced else []),
                "migration time")
        require(all(0 <= row[1] <= nf for row in moves), "migration extent")
        moved = sum(v[2] for v in moves)
        if forced:
            ledger, history = h["moving-ledger"], h["moving-history"]
            require(ledger[0] == history[0] == 4 and ledger[1] == 176*sum(i[3] for i in steps)
                    and history[1] % 304 == 0 and moved == ledger[1]+history[1], "migration payload")
        migration += moved
        extra += sum(v[3] for v in moves)
        require(len(s["WRITE"]) == (b-a if writer else 0), "writer census")
        if writer:
            calls = sum(j % width != 0 for j in range(a+1, b+1))+2*int(resumed)
            output = h["output-cells"]
            require(output[0] == calls and output[1] % 176 == 0, "output cell traffic")
            face_bytes = 0
            if sparse:
                output_faces = h["output-faces"]
                require(output_faces[0] == calls and output_faces[1] % 304 == 0, "output face traffic")
                face_bytes = output_faces[1]
            require(output[1]+face_bytes == initial+sum(v[-1] for v in s["ROUTE"]),
                    "output payload counters")
        routes = []
        check = 0
        for j, data in enumerate(s["ROUTE"]):
            k, retained, faces, produced, kept, remote, sent, advance, saved = data
            sync = (j+a+1) % width == 0
            require(k == j+1 and s["CLOSE"][j][:2] == (k, (j+a)//width), "clock trace")
            require(faces == (nf if sparse else 0) and kept <= produced <= faces
                    and kept+remote <= faces and sent+kept <= 2*produced, "face counters")
            require(retained == (0 if sync else kept+remote if sparse else nf), "face history")
            if sparse:
                require(produced in (nf//ranks, -(-nf//ranks)), "face imbalance")
            if writer:
                idx, root, size, own, recv, count, here, away, digest = s["WRITE"][j]
                require(idx == k and root == (ranks-1 if k % 2 else 0), "chosen writer")
                require(size == (0 if sync else n) and count == (nf if sparse and not sync else 0),
                        "output row census")
                require(own+recv == (size if root == rank else 0) and
                        here+away == (count if root == rank else 0), "output on non-writer")
                require(own == (steps[j][0] if rank == root else 0) and here <= retained and
                        write_bytes(recv, away) == saved, "nonlocal output volume")
                require(digest == 8*(ranks-1)+49*int(rank != root), "file digest packet")
                check += digest
            peak = max(peak, retained)
            routes.append((produced, kept, remote, sent, advance, saved))
        if sparse:
            produced, kept, remote, sent, _, _ = map(sum, zip(*routes))
            require(h["moving-face"] == (b-a, remote*152, ((b-a)*nf-produced)*152),
                    "independent halo volume")
        require(initial+check+sum(v[-2]+v[-1] for v in routes+moves) == received, "total traffic")
        hashes += check
        traffic.append(routes)
        total += received
        closes.append([c[2] for c in s["CLOSE"]])
        plans.append(s["PLAN"])
        require(len(s["PLAN"]) == (0 if forced else (b-1)//width+1), "placement history")
    require(len(pins) == ranks and len({host for host, _ in pins}) == min(ranks, 2), "affinity")
    output = dict(ranks=ranks, seconds=case["seconds"], peak_kib=max(memory),
                  max_advance_seconds=max(times))
    if serial:
        return output

    if resumed:
        require(tuple(map(sum, zip(*opening))) == serial_ledger[1], "resumed ledger")
    cuts = placements(plans, closes, a, b, width, n)

    # Count the predictor, rate and checkpoint messages independently. A packet
    # exchange has an 8-byte count per peer and 17 bytes of framing per row.
    def gather(payload):
        return (ranks-1)*(8*ranks+payload)

    checkpoint = gather(193*n+(304*nf if sparse else 0))
    if writer:
        require((resumed and 0 < startup <= 2*write_bytes(n, nf if sparse else 0))
                or (not resumed and startup == 0), "restart readback")
    else:
        require(startup == (2*checkpoint if resumed else 0) and extra == (4*checkpoint if forced else 0),
                "checkpoint replay volume")
    active = saved = halo = 0
    for j, reports in enumerate(zip(*traffic, strict=True)):
        produced, kept, remote, sent, step, write = map(sum, zip(*reports))
        sync = (j+a+1) % width == 0
        cells, pending, outbound, inbound, deferred = map(sum, zip(*(v[j] for v in ledgers)))
        require((cells, pending) == serial_ledger[a+j][:2], "pending census")
        require(outbound == inbound and deferred <= outbound <= n and
                (not outbound or forced and j % width == 1), "cell migration")
        require(sum(c[j] for c in closes) == int(ticks[a+j][3]), "global cell closes")
        require(remote == sent and produced == (nf if sparse else 0), "unbalanced sends")
        if sparse:
            require(nf <= kept+remote <= 2*nf, "incomplete face coverage")
        rate = 113*n+(72*nf if sync else 0) if sparse else 154*nf
        require(step == gather(145*n)+gather(rate)+152*remote, "advance payload")
        if writer:
            require(write == 0 if sync else 0 < write <= write_bytes(n, nf if sparse else 0),
                    "single writer volume")
        else:
            require(write == (0 if sync else checkpoint), "output volume")
        active += step
        saved += write
        halo += remote*152
    return dict(output, cuts=cuts, advance_bytes=active, face_halo_bytes=halo, peak_retained_faces=peak,
                checkpoint_bytes=saved+startup+extra, migration_bytes=migration,
                digest_bytes=hashes, total_bytes=total)


def verify(run):
    require(re.fullmatch("[0-9a-f]{40}", run["source"]) and
            re.fullmatch("[0-9a-f]{64}", run["binary"]), "source or driver identity")
    meta = run["segments"]
    policies = WRITERS if "writer" in meta else POLICIES
    require(set(meta) == set(policies), "missing execution")
    current = hashlib.sha256((HERE/"run.py").read_bytes()).hexdigest()
    require(run["runner"] == current or (run["runner"] == LEGACY and policies is POLICIES), "runner")
    problem, mode = run["problem"], run["mode"]
    require(problem in ("gas", "wave", "irregular") and mode in ("mixed", "deep", "switch"), "case")
    n, end = (64, 2**-19) if problem == "irregular" else (512, 1/512)
    width = 16 if mode == "deep" else 4
    small, large = meta["prefix"]["ranks"], meta["direct"]["ranks"]
    require(meta["serial"]["ranks"] == 1 and 2 <= small < large and small % 2 == large % 2 == 0 and
            all(meta[k]["ranks"] == large for k in set(meta)-{"serial","prefix"}), "rank layout")
    ledger, ticks = trace(meta["serial"]["reports"][0], 0, width*4, False)
    require(ledger[1][1] > 0, "missing pending flux")
    for j, t in enumerate(ticks, 1):
        require(ledger[j-1][0] == (n if j % width else 0) and ledger[j-1][2:] == (0, 0, 0),
                "serial ledger")
        time, tick, total, closes, faces, solves, rho, p, gcl, budget, projection, digest = t
        require(float(time) == j*end/len(ticks) and int(total) == 1 << 20 and
                int(tick)*width == ((j-1)%width+1)*int(total), "dyadic clock")
        require(0 <= int(closes) <= n and int(faces) >= 0 and int(solves) > 0 and
                all(0 < float(v) < math.inf for v in (rho, p)) and 0 <= float(gcl) <= 1e-12
                and 0 <= float(budget) <= 1e-10 and 0 <= float(projection) <= 1e-9 and
                re.fullmatch("[0-9a-f]{64}", digest), "physical gate")
    nf = int(ticks[-1][4])
    require(nf > 0 and all(int(t[4]) == nf for t in ticks[width-1::width]), "canonical faces")
    result = {k: segment(v, k, policies[k], ticks, ledger, width, n, nf) for k, v in meta.items()}
    for rank, (a, b) in enumerate(zip(meta["direct"]["reports"], meta["baseline"]["reports"], strict=True)):
        x, y = stats(a, rank), stats(b, rank)
        require(x["PLAN"] == y["PLAN"] and x["CLOSE"] == y["CLOSE"], "changed owner schedule")
    if policies is WRITERS:
        for tag, base in (("writer", "direct"), ("classic", "baseline")):
            for rank, (a, b) in enumerate(zip(meta[tag]["reports"], meta[base]["reports"], strict=True)):
                x, y = stats(a, rank), stats(b, rank)
                for key in ("PLAN", "CLOSE"):
                    require(x[key] == y[key], "writer changed ownership")
                require([r[:-1] for r in x["ROUTE"]] == [r[:-1] for r in y["ROUTE"]],
                        "writer changed routing or integration")
    return dict(job=run["job"], problem=problem, mode=mode, ticks=len(ticks), faces=nf,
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
