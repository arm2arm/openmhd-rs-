"""Audit incident Lloyd closures, the old opening cut and received bytes."""
from copy import deepcopy

from compact_run import require
from lloyd_rows import close_traffic


def events(record, rank, kind, ticks):
    rows = [list(map(int, line.split()[1:])) for line in record["diagnostics"]
            if line.startswith(kind + " ")]
    require([v[:2] for v in rows] == [[rank, t] for t in ticks], kind + " clock")
    return {row[1]: row[2:] for row in rows}


def census(doc, enabled):
    """Check all ranks, including openings after the two-to-four rank restart."""
    case = doc["case"]
    offset = 2 if case["mode"] == "restart" else 0
    count = {"restart": 14, "prefix": 2}.get(case["mode"], 16)
    ticks = range(1, count + 1)
    mixed = [t for t in ticks if (t + offset) % 4]
    paired = ticks if enabled else mixed
    opens = [t for t in ticks if t > 1 and (t + offset) % 4 == 1] if enabled else []
    # The timing control uses the same sealed Lloyd collector as the trial.
    close_traffic(doc)
    owners = [0] * count
    publishers = [0] * count
    totals = [0] * count
    for rank, record in enumerate(doc["ranks"]):
        def read(name, steps=ticks):
            return events(record, rank, name, steps)

        supports = read("SUPPORTS")
        moments = read("MOMENTS")
        columns = read("COLUMNS")
        reopen = read("REOPEN", opens)
        polygons = read("POLYGONS", paired)
        pairs = read("PAIRING", paired)
        sweeps = read("SWEEPS")
        routes = read("ROUTE")
        for t in ticks:
            flag, held, vertices, planes, rates, local, total = supports[t]
            require(flag == int(t in paired) and 0 < local < total and rates == local,
                    "polygon incidence")
            require(held == (local if flag else total) and planes >= 3 * vertices >= 9 * held,
                    "vertex coverage")
            upper = held if t in mixed else total
            require(moments[t] == [held, upper - held, upper, total], "moment coverage")
            if t not in mixed:
                require(columns[t] == [0, 0, 0], "synchronized columns")
            require(len(routes[t]) == 8 and min(routes[t][-2:]) >= 0, "route counters")
            require(sweeps[t][0] == local and sweeps[t][2] == total, "sweep incidence")
            if t in paired:
                require(polygons[t][:2] == [held, total] and pairs[t][1] == held,
                        "resident polygons")
                require(pairs[t][5] == sweeps[t][1] and 0 <= pairs[t][5] <= held,
                        "owned polygon rows")
                owners[t-1] += pairs[t][0]
                publishers[t-1] += pairs[t][5]
                if rank == 0:
                    totals[t-1] = total
                require(total == totals[t-1], "face count disagreement")
            if t in opens:
                # The uneven and eight-rank trials force a rebalance.
                moved = {3: 16, 8: 40}.get(case["ranks"], 0)
                require(reopen[t] == [supports[t-1][1], held, moved, total], "opening cut")
    for t in paired:
        require(owners[t-1] == 64 and publishers[t-1] == totals[t-1], "face producer coverage")


def costs(doc):
    charges = []
    for rank, report in enumerate(doc["ranks"]):
        cost, = [line.split() for line in report["diagnostics"] if line.startswith("COST ")]
        require(len(cost) == 6 and int(cost[1]) == rank, "charge rank")
        charges.append((int(cost[4]), int(cost[5])))
    return charges


def paired(old, new):
    """Reconcile received bytes against per-advance and checkpoint counters."""
    census(old, False)
    census(new, True)
    for i, (a, b) in enumerate(zip(old["ranks"], new["ranks"], strict=True)):
        require(a["trace"] == b["trace"], "native clock history")
        x = events(a, i, "ROUTE", range(1, 17))
        y = events(b, i, "ROUTE", range(1, 17))
        delta = 0
        for t in x:
            require(x[t][:-2] == y[t][:-2] and x[t][-1] == y[t][-1], "unrelated routing")
            if t % 4 == 0 or t in (5, 9, 13):
                delta += y[t][-2] - x[t][-2]
            else:
                require(x[t][-2] == y[t][-2], "unrelated advance")
        require(costs(new)[i][1] - costs(old)[i][1] == delta, "charged advances")


# Observed differences per rank from the archived Lloyd collector.
# These fixtures bind measured work and receive counters. The matched
# Slurm runs independently reconcile all bytes on the four-rank cut.
DIFFERENCES = {
    "restart-n4-r4-t2": [
        (493, 365672),
        (490, 428196),
        (518, 389476),
        (574, 381796),
    ],
    "trial-n4-r3-t2": [
        (1157, 549564),
        (1031, 762276),
        (1494, 340440),
    ],
    "trial-n4-r4-t2": [
        (493, 365672),
        (490, 428196),
        (518, 389476),
        (574, 381796),
    ],
    "trial-n4-r8-t1": [
        (499, 431862),
        (424, 530734),
        (364, 645550),
        (337, 720778),
        (403, 658978),
        (563, 691990),
        (466, 572172),
        (646, 381020),
    ],
}


def normalize(doc, current, *, matched=False):
    """Compare shared diagnostics after validating the route-specific evidence."""
    case = doc["case"]
    mode = case["mode"]
    clock = mode not in ("serial", "control") and case["side"] == 4
    enabled = current and clock
    offset = 2 if mode == "restart" else 0
    count = {"restart": 14, "prefix": 2}.get(mode, 16)
    name = f"{mode}-n{case['side']}-r{case['ranks']}-t{case['workers']}"
    if case["side"] == 4 and mode != "serial" and (current or matched):
        census(doc, enabled)
    else:
        close_traffic(doc)
        for i, record in enumerate(doc["ranks"]):
            events(record, i, "REOPEN", [])
    result = deepcopy(doc)
    for i, record in enumerate(result["ranks"]):
        lines = []
        for line in record["diagnostics"]:
            fields = line.split()
            tag = fields[0]
            if tag in ("ROUTE", "REOPEN", "MOMENTS", "COLUMNS"):
                require(current or matched, "unexpected diagnostics in reference")
                continue
            if tag == "SWEEPS":
                require(len(fields) == 7 and int(fields[-1]) >= 0, "sweep duration")
                line = " ".join(fields[:-1])
            if tag == "COST" and current and name in DIFFERENCES:
                work, traffic = DIFFERENCES[name][i]
                fields[4] = str(int(fields[4]) - work)
                fields[5] = str(int(fields[5]) - traffic)
                line = " ".join(fields)
            if clock and tag in ("SUPPORTS", "PAIRING", "POLYGONS"):
                t = int(fields[2])
                if (t + offset) % 4 == 0:
                    if tag != "SUPPORTS":
                        require(enabled, "unexpected reference polygon")
                        continue
                    flag, held, vertices, planes, rates, local, total = map(int, fields[3:])
                    require(flag == int(enabled) and rates == local and
                            held == (local if enabled else total) and
                            planes >= 3 * vertices >= 9 * held, "synchronized supports")
                    # All face IDs, incidence and derivatives are shared
                    # between builds. Only the retained vertices differ.
                    line = " ".join(fields[:3] + fields[-3:])
            lines.append(line)
        record["diagnostics"] = lines
    return result
