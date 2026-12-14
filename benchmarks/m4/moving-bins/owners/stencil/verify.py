"""Audit moving gas stencil subscriptions, byte counts and serial replay."""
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
from halo.verify import compact as face_packet, halos, placements, segment, stats

MODES = dict(serial="forced", prefix="stencil", restart="stencil",
             forced="stencil-force", baseline="writer", direct="stencil")


def compact(folder):
    run = face_packet(folder)
    hosts = {}
    for name, part in run["segments"].items():
        for i, row in enumerate(part["reports"]):
            lines = (folder/f"{name}-{i}.log").read_text().splitlines()
            # Keep host ordinals consistent across simultaneous steps.
            binding, = [json.loads(v[8:]) for v in lines if v.startswith("binding ")]
            row["node"] = hosts.setdefault(binding["node"], len(hosts))
            row["predict"] = [v for v in lines if v.startswith(("GAS ", "FOLD "))]
    return run


def predictions(row, rank, start, stop, width):
    by_key = {"GAS": {}, "FOLD": {}}
    expected = [k for k in range(1, stop-start+1) if (k+start) % width]
    for v in row["predict"]:
        kind, owner, step, *data = v.split()
        require(kind in by_key and int(owner) == rank and len(data) == 5, "prediction record")
        values = tuple(map(int, data))
        require(min(values) >= 0 and int(step) not in by_key[kind], "duplicate or invalid record")
        by_key[kind][int(step)] = values
    for series in by_key.values():
        require(list(series) == expected, "missing or surplus gas halo")
    return by_key["GAS"], by_key["FOLD"]


def check_run(part, name, ticks, ledger, width, n, nf):
    forced = name == "forced"
    resume = name == "restart"
    start, stop = 2 if resume else 0, 2 if name == "prefix" else len(ticks)
    ranks = part["ranks"]
    require(len(part["reports"]) == ranks and 0 < part["seconds"] < math.inf and
            part["checkpoint"] == ticks[stop-1][-1], "execution extent")
    pins, times, memory, ledgers, opening, plans, closes, counter = set(), [], [], [], [], [], [], []
    total = startup = migration = extra = digests = peak_gas = 0
    for r, row in enumerate(part["reports"]):
        cpu, = row["cpus"]
        pins.add((row["node"], cpu))
        steps, physical = trace(row, r, stop-start, resume)
        require(physical == ticks[start:stop], "serial divergence")
        if resume:
            opening.append(steps.pop(0))
            require(opening[-1][2:] == (0, 0, 0), "restart migration")
        ledgers.append(steps)
        gas, fold = predictions(row, r, start, stop, width)
        s, h = stats(row, r), halos(row, r)
        require(set(h) == ({"moving-face", "moving-gas", "moving-fold"} |
                ({"moving-history", "moving-ledger"} if forced else {"output-cells", "output-faces"})),
                "halo set")
        (time, rss, work, received), = s["COST"]
        require(work > 0 and len(s["ROUTE"]) == len(steps) == len(s["CLOSE"]), "events")
        times.append(time)
        memory.append(rss)
        total += received
        plans.append(s["PLAN"])
        closes.append([c[2] for c in s["CLOSE"]])
        require(len(s["PLAN"]) == (0 if forced else (stop-1)//width+1), "placement history")
        (initial,), = s["OPEN"]
        require(resume or initial == 0, "spurious startup traffic")
        startup += initial
        moves = s["MOVE"]
        require([v[0] for v in moves] == ([2+i*width for i in range(4)] if forced else []),
                "migration schedule")
        moved = sum(v[2] for v in moves)
        migration += moved
        extra += sum(v[3] for v in moves)
        if forced:
            cell, face = h["moving-ledger"], h["moving-history"]
            require(cell[0] == face[0] == 4 and face[1] % 304 == 0 and
                    cell[1] == sum(step[3] for step in steps)*176 and
                    moved == cell[1]+face[1], "migration counts")
        require(len(s["WRITE"]) == (0 if forced else len(steps)), "writer controls")
        sums = {}
        local = []
        check = 0
        for k, route in enumerate(s["ROUTE"], 1):
            idx, retained, faces, produced, kept, remote, sent, advance, saved = route
            sync = (k+start) % width == 0
            require(idx == k and s["CLOSE"][k-1][:2] == (k, (k+start-1)//width), "clock")
            require(faces == nf and produced in (nf//ranks, -(-nf//ranks)) and
                    kept <= produced and kept+remote <= nf and sent+kept <= 2*produced and
                    retained == (0 if sync else kept+remote), "face history")
            if not forced:
                j, writer, cells, own, recv, count, here, away, digest = s["WRITE"][k-1]
                require(j == k and writer == (ranks-1 if k % 2 else 0), "writer")
                require((cells, count) == ((0, 0) if sync else (n, nf)) and
                        own+recv == (cells if r == writer else 0) and
                        here+away == (count if r == writer else 0) and here <= retained and
                        own == (steps[k-1][0] if r == writer else 0), "output census")
                require(saved == recv*176+away*304 and
                        digest == 8*(ranks-1)+49*int(r != writer), "writer bytes")
                check += digest
            incoming = outgoing = fold_in = fold_out = 0
            if not sync:
                size, owned, local_gas, incoming, outgoing = gas[k]
                length, source, own, fold_in, fold_out = fold[k]
                root = (k+start-1) % width % ranks
                require(size == length == n and local_gas == owned == source and
                        local_gas+incoming <= n, "gas census")
                require(own == (owned if root == r else 0) and
                        own+fold_in == (n if root == r else 0) and
                        own+fold_out == owned, "reduction recipient")
                require(owned == (steps[k-1][0]+steps[k-1][2]-steps[k-1][3]), "producer ownership")
                peak_gas = max(peak_gas, local_gas+incoming)
            local.append((produced, remote, sent, advance, saved, incoming, outgoing, fold_in, fold_out))
        digests += check
        for stage, records, size in (("moving-gas", gas, 56), ("moving-fold", fold, 96)):
            sums[stage] = (len(records), sum(v[3] for v in records.values())*size,
                           sum(n-v[1] for v in records.values())*size)
        sums["moving-face"] = (len(local), sum(v[1] for v in local)*152,
                               sum(nf-v[0] for v in local)*152)
        require(all(h[key] == v for key, v in sums.items()), "independent halo volume")
        if not forced:
            cells, faces = h["output-cells"], h["output-faces"]
            require(cells[0] == faces[0] == len(gas)+2*int(resume) and cells[1] % 176 == 0
                    and faces[1] % 304 == 0 and cells[1]+faces[1] == initial+sum(v[4] for v in local),
                    "checkpoint volume")
        require(initial+check+sum(v[3]+v[4] for v in local)+sum(v[2]+v[3] for v in moves)
                == received, "total traffic")
        counter.append(local)

    require(len(pins) == ranks and len({node for node, _ in pins}) == 2, "rank affinity")
    if resume:
        require(tuple(map(sum, zip(*opening))) == ledger[1], "resumed ledger")
    cuts = placements(plans, closes, start, stop, width, n)

    def gathered(body):
        return (ranks-1)*(8*ranks+body)

    checkpoint = gathered(193*n+304*nf)
    require(extra == (4*checkpoint if forced else 0), "migration readback")
    active = saved = sparse = predictor = common = reduction = 0
    corners = set()
    for j, reports in enumerate(zip(*counter, strict=True)):
        produced, remote, sent, advance, write, incoming, outgoing, recv, send = map(sum, zip(*reports))
        k = j+start
        sync = (k+1) % width == 0
        count, pending, moved, received, deferred = map(sum, zip(*(v[j] for v in ledgers)))
        require((count, pending) == ledger[k][:2] and
                0 <= deferred <= moved == received <= n and
                (not moved or forced and k % width == 1), "cell ledger")
        require(sum(c[j] for c in closes) == int(ticks[k][3]), "global cell closes")
        require(produced == nf and remote == sent and incoming == outgoing and recv == send,
                "unbalanced halo")
        rate = gathered(113*n+(72*nf if sync else 0))
        # One magnetic or full block per rank. Each has 17 B packet
        # framing, a 64 B envelope and 24 B of identity/clock/count.
        block = gathered(105*ranks+(72 if sync else 32)*n)
        halo = 56*incoming+96*recv
        summary = advance-rate-152*remote-halo-block
        if sync:
            require(summary == write == 0, "synchronization payload")
        else:
            # One reduction result. 96 B of fixed data plus three
            # binary64 values per occupied auxiliary grid site.
            nodes, = [v for v in (1, 8, 64) if summary == gathered(177+24*v)]
            corners.add(nodes)
            require(write == checkpoint if forced else 0 < write <= n*176+nf*304,
                    "pending image payload")
        active += advance
        saved += write
        predictor += halo+block+summary
        common += block
        sparse += 56*incoming
        reduction += 96*recv+summary
    require(len(corners) == 1 and n >= peak_gas > 0, "auxiliary grid or coverage")
    return dict(ranks=ranks, seconds=part["seconds"], peak_kib=max(memory),
                max_advance_seconds=max(times), cuts=cuts, peak_gas=peak_gas,
                corner_count=corners.pop(), gas_bytes=sparse, field_and_sync_bytes=common,
                reduction_bytes=reduction, prediction_bytes=predictor, advance_bytes=active,
                checkpoint_bytes=saved+startup+extra, migration_bytes=migration,
                digest_bytes=digests, total_bytes=total)


def verify(run):
    meta = run["segments"]
    require(set(meta) == set(MODES) and all(meta[k]["policy"] == v for k, v in MODES.items()),
            "unexpected policy or comparison")
    require(run["runner"] == hashlib.sha256((HERE/"run.py").read_bytes()).hexdigest() and
            re.fullmatch("[0-9a-f]{40}", run["source"]) and
            re.fullmatch("[0-9a-f]{64}", run["binary"]), "runner, source or binary")
    problem, mode = run["problem"], run["mode"]
    require(problem in ("gas", "wave", "irregular") and mode in ("mixed", "deep", "switch"), "case")
    n, end = (64, 2**-19) if problem == "irregular" else (512, 1/512)
    width = 16 if mode == "deep" else 4
    small, large = meta["prefix"]["ranks"], meta["direct"]["ranks"]
    require(meta["serial"]["ranks"] == 1 and 2 <= small < large and small % 2 == large % 2 == 0
            and all(meta[k]["ranks"] == large for k in set(meta)-{"serial", "prefix"}), "rank layout")
    ledger, ticks = trace(meta["serial"]["reports"][0], 0, width*4, False)
    nf = int(ticks[-1][4])
    require(nf > 0 and ledger[1][1] > 0, "pending control")
    for j, t in enumerate(ticks, 1):
        time, tick, total, closes, faces, solves, rho, p, gcl, budget, projection, digest = t
        require(ledger[j-1][0] == (n if j % width else 0) and ledger[j-1][2:] == (0, 0, 0)
                and float(time) == j*end/len(ticks) and int(total) == 1 << 20 and
                int(tick)*width == ((j-1) % width+1)*int(total), "clock or ledger")
        require(0 <= int(closes) <= n and 0 <= int(faces) <= nf and (j % width or int(faces) == nf)
                and int(solves) > 0 and all(0 < float(v) < math.inf for v in (rho, p))
                and 0 <= float(gcl) <= 1e-12 and 0 <= float(budget) <= 1e-10
                and 0 <= float(projection) <= 1e-9 and re.fullmatch("[0-9a-f]{64}", digest),
                "physical gate")
    result = {}
    for key, part in meta.items():
        if key in ("serial", "baseline"):
            require(not any(row["predict"] for row in part["reports"]), "unexpected prediction")
            result[key] = segment(part, key, MODES[key], ticks, ledger, width, n, nf)
        else:
            result[key] = check_run(part, key, ticks, ledger, width, n, nf)
    if run["parallel"]:
        # Prefix and restart share a lane. The other four steps can run
        # at the same time as either member of that pair.
        for pair in ("prefix", "restart"):
            cores = [(r["node"], r["cpus"][0])
                     for tag in ("serial", pair, "forced", "direct", "baseline")
                     for r in meta[tag]["reports"]]
            require(len(cores) == len(set(cores)), "overlapping simultaneous steps")
    ref = result["baseline"]
    ref["prediction_bytes"] = (large-1)*(8*large+145*n)*len(ticks)
    for rank, (a, b) in enumerate(zip(meta["direct"]["reports"], meta["baseline"]["reports"], strict=True)):
        actual, expected = stats(a, rank), stats(b, rank)
        for key in ("PLAN", "CLOSE", "WRITE"):
            require(actual[key] == expected[key], "changed workload, writer or partition")
        require([v[:7]+v[-1:] for v in actual["ROUTE"]] == [v[:7]+v[-1:] for v in expected["ROUTE"]],
                "changed face routes")
    require(ref["advance_bytes"]-ref["prediction_bytes"] ==
            result["direct"]["advance_bytes"]-result["direct"]["prediction_bytes"],
            "unexplained advance bytes")
    return dict(job=run["job"], problem=problem, mode=mode, parallel=run["parallel"],
                ticks=len(ticks), faces=nf, cells=n,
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
