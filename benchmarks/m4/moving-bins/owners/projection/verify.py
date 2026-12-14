"""Audit the measured distributed screen and compare native scientific traces."""
import argparse
from copy import deepcopy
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
from halo.verify import halos, segment, stats
from stencil.verify import check_run, compact as gas_packet, predictions

MODES = dict(serial="forced", prefix="projection", restart="projection",
             forced="projection-force", baseline="stencil", direct="projection")
WIDTH = {"screen-row": 24, "screen-column": 24, "screen-products": 8, "screen-sum": 8}


def compact(folder):
    run = gas_packet(folder)
    for name, part in run["segments"].items():
        for i, row in enumerate(part["reports"]):
            lines = (folder/f"{name}-{i}.log").read_text().splitlines()
            row["screen"] = [s for s in lines if s.startswith("SCREEN ")]
    return run


def rounds(row, r, a, b, width, n, ranks):
    gas, _ = predictions(row, r, a, b, width)
    events = {k: {} for k in gas}
    for line in row["screen"]:
        tag, rank, tick, key, *data = line.split()
        k = int(tick)
        require(tag == "SCREEN" and int(rank) == r and k in events and
                key in WIDTH and key not in events[k], "repeated action identity")
        values = tuple(map(int, data))
        calls, count, produced, kept, incoming, outgoing = values
        require(calls > 0 and min(values) >= 0 and kept <= produced and kept+incoming <= count
                and outgoing <= produced*(ranks-1), "screen sizes")
        root = (k+a-1) % width % ranks
        own = gas[k][1]
        if key == "screen-sum":
            require((count, produced, kept, incoming, outgoing) ==
                    (1, int(root == r), int(root == r), int(root != r),
                     (ranks-1)*int(root == r)), "scalar broadcast")
        elif key == "screen-products":
            require((count, produced, kept, incoming, outgoing) ==
                    (n, own, own*int(r == root), (n-own)*int(r == root),
                     own*int(r != root)), "ordered scalar fold")
        else:
            require((count, produced) == (n, own), "projection owner")
        events[k][key] = values
    require(all(v.keys() == WIDTH.keys() for v in events.values()), "missing action")
    h = halos(row, r)
    for key, size in WIDTH.items():
        records = [v[key] for v in events.values()]
        calls = sum(s[0] for s in records)
        sparse = sum(s[0]*s[4]*size for s in records)
        full = sum(s[0]*(s[1]-s[2])*size for s in records)
        require(h.get(key) == (calls, sparse, full), "independent repeated halo counts")
    for group in events.values():
        u, v, p, q = (group[k][0] for k in WIDTH)
        # One physical curl. Each correction contributes one dual RHS,
        # and successive corrections have one intervening direct curl.
        require(u == v and p == q, "unpaired matrix or scalar actions")
    return events


def projected(part, name, ticks, ledger, width, n, nf):
    a = 2 if name == "restart" else 0
    b = 2 if name == "prefix" else len(ticks)
    ranks = part["ranks"]
    groups = []
    actual = paid = scalar = vectors = peak = 0
    # The previous auditor expects one common rate packet per cell.
    # Check every new packet and retain both measured totals before
    # comparing the unchanged terms with that auditor on a private copy.
    old = deepcopy(part)
    for r, (row, copy) in enumerate(zip(part["reports"], old["reports"], strict=True)):
        entries = rounds(row, r, a, b, width, n, ranks)
        groups.append(entries)
        copy["halo"] = [s for s in row["halo"] if "stage=screen-" not in s]
        extra = {}
        for k, group in entries.items():
            owned = group["screen-row"][2]
            peak = max(peak, owned)
            matrix = sum(group[key][0]*group[key][4]*size
                         for key, size in WIDTH.items() if size == 24)
            fold = sum(group[key][0]*group[key][4]*size
                       for key, size in WIDTH.items() if size == 8)
            # New: count (8), frame (17), SHA envelope (64) and six words per peer.
            # Existing: count per peer and 113 bytes per nonlocal cell.
            summary = (ranks-1)*137
            reference = (ranks-1)*8+113*(n-owned)
            extra[k] = matrix+fold+summary-reference
            paid += summary
            scalar += fold
            vectors += matrix
        s = stats(row, r)
        (cost,) = s["COST"]
        actual += cost[-1]
        for j, line in enumerate(row["stats"]):
            fields = line.split()
            if fields[0] == "ROUTE":
                fields[-2] = str(int(fields[-2])-extra.get(int(fields[2]), 0))
            elif fields[0] == "COST":
                fields[-1] = str(int(fields[-1])-sum(extra.values()))
            copy["stats"][j] = " ".join(fields)

    rows = sums = 0
    for k in groups[0]:
        for key in WIDTH:
            exchange = [group[k][key] for group in groups]
            require(len({x[0] for x in exchange}) == 1 and
                    sum(x[4] for x in exchange) == sum(x[5] for x in exchange), "unbalanced screen")
        rows += groups[0][k]["screen-row"][0]
        sums += groups[0][k]["screen-sum"][0]
    result = check_run(old, name, ticks, ledger, width, n, nf)
    common = len(groups[0])*(ranks-1)*(8*ranks+113*n)
    delta = paid+scalar+vectors-common
    require(result["total_bytes"]+delta == actual, "unexplained projection traffic")
    result.update(total_bytes=actual, advance_bytes=result["advance_bytes"]+delta,
                  common_rate_bytes=common, summary_bytes=paid, vector_bytes=vectors,
                  scalar_bytes=scalar, actions=rows, products=sums, peak_owned=peak)
    return result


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
        if key == "serial":
            require(not any(row["predict"] or row["screen"] for row in part["reports"]), "unexpected prediction")
            result[key] = segment(part, key, MODES[key], ticks, ledger, width, n, nf)
        elif key == "baseline":
            require(not any(row["screen"] for row in part["reports"]), "unexpected screen")
            result[key] = check_run(part, "direct", ticks, ledger, width, n, nf)
        else:
            result[key] = projected(part, key, ticks, ledger, width, n, nf)
    if run["parallel"]:
        # Prefix and restart share a lane. The other four steps can run
        # at the same time as either member of that pair.
        for pair in ("prefix", "restart"):
            cores = [(r["node"], r["cpus"][0])
                     for tag in ("serial", pair, "forced", "direct", "baseline")
                     for r in meta[tag]["reports"]]
            require(len(cores) == len(set(cores)), "overlapping simultaneous steps")
    ref = result["baseline"]
    new = result["direct"]
    for rank, (a, b) in enumerate(zip(meta["direct"]["reports"], meta["baseline"]["reports"], strict=True)):
        require(a["predict"] == b["predict"], "changed gas rows")
        actual, expected = stats(a, rank), stats(b, rank)
        for key in ("PLAN", "CLOSE", "WRITE"):
            require(actual[key] == expected[key], "changed workload, writer or partition")
        require([v[:7]+v[-1:] for v in actual["ROUTE"]] == [v[:7]+v[-1:] for v in expected["ROUTE"]],
                "changed face routes")
    require(new["advance_bytes"]-new["vector_bytes"]-new["scalar_bytes"]-new["summary_bytes"] ==
            ref["advance_bytes"]-new["common_rate_bytes"], "unexplained advance bytes")
    require(new["products"] > 0 and new["actions"] > 0 and new["peak_owned"] < n,
            "no distributed work")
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
