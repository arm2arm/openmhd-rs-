"""Cross-check owner trajectories, clocks, divergence summaries and native images."""
import math
import re

from compact_run import require


def totals(ranks):
    received = 0
    exchanges = []
    for rank, record in enumerate(ranks):
        lines = record["diagnostics"]
        cost, = [v.split() for v in lines if v.startswith("COST ")]
        require(len(cost) == 6 and cost[1] == str(rank) and int(cost[5]) >= 0, "COST")
        received += int(cost[5])
        exchanges.append([v for v in lines if v.startswith("LLOYD ")])
    return received, exchanges


def check_histories(records, cases, source, binary, runner):
    require(len(records) == len(cases), "case matrix")
    jobs = set()
    reference = {}
    endpoints = {}
    for name, mode, side, size, workers, active in cases:
        wave = side != 4
        doc = records[name]
        case = doc["case"]
        require(case.get("side", side) == side, "resolution")
        require((case["mode"], case["wave"], case["ranks"], case["workers"]) ==
                (mode, wave, size, workers), "shape")
        require(case["source"] == source and case["binary"] == binary
                and case["runner"] == runner, "source or executable")
        require(all(re.fullmatch("[0-9a-f]{64}", doc[key]) for key in
                    ("workflow", "receipt", "checkpoint")) and doc["workflow"] not in jobs, "ID")
        jobs.add(doc["workflow"])
        check_trajectory(doc, side, active, reference, endpoints)


def check_trajectory(doc, side, active, reference, endpoints):
    """Match one candidate to the serial ticks and ownership ledger for this build."""
    case = doc["case"]
    mode, size = case["mode"], case["ranks"]
    wave = side != 4
    require(len(doc["ranks"]) == size, "rank inventory")
    offset = 2 if mode == "restart" else 0
    count = {"prefix": 2, "restart": 14}.get(mode, 16)
    pending = total = 0
    counts = [[0] * 5 for _ in range(count)]
    for rank, record in enumerate(doc["ranks"]):
        rows = [s.split() for s in record["trace"]]
        if mode == "restart":
            resume = rows.pop(0)
            require(resume[:2] == ["RESUME", str(rank)] and
                    resume[4:] == ["0"] * 3 and case["parent"] == endpoints["prefix"], "restart parent")
            total += int(resume[2])
            pending += int(resume[3])
        diag = record["diagnostics"]
        pred = [s.split() for s in diag if s.startswith("PREDICTED ")]
        div = [s.split() for s in diag if s.startswith("DIVB ")]
        require(len(rows) == count and len(pred) == (count if active else 0), "tick count")
        require(len(div) == (4 if wave else 0), "divergence coverage")
        for j, row in enumerate(rows, 1):
            require(len(row) == 20 and row[:3] == ["TICK", str(rank), str(j)]
                    and float(row[8]) == (j/8192 if wave else (j+offset)*2.**-23)
                    and all(0 < float(v) < math.inf for v in row[14:16])
                    and 0 <= float(row[16]) <= 1e-12 and 0 <= float(row[17]) <= 1e-10
                    and 0 <= float(row[18]) <= 1e-9 and re.fullmatch("[0-9a-f]{64}", row[19]),
                    "invalid state, clock or budget")
            cells, waiting, sent, received, outbound = map(int, row[3:8])
            require(0 <= waiting <= cells and 0 <= outbound <= sent and received >= 0,
                    "ownership counters")
            for i, value in enumerate((cells, waiting, sent, received, outbound)):
                counts[j-1][i] += value
            if active:
                expected = [2, 64, 0] if not wave and (j+offset) % 4 == 1 else [0]*3
                require(pred[j-1][:3] == ["PREDICTED", str(rank), str(j)]
                        and list(map(int, pred[j-1][3:])) == expected, "prediction inventory")
        for j, row in enumerate(div, 1):
            require(len(row) == 15 and row[1:3] == [str(rank), str(j*4)]
                    and float(row[3]) == j/2048 and row[4] == str(side**3)
                    and all(math.isfinite(float(x)) for x in row[5:14])
                    and re.fullmatch("[a-f0-9]{64}", row[14]), "divergence report")
        history = [r[8:] for r in rows], [r[2:] for r in div]
        if mode == "serial":
            reference[side] = history, counts
        (ticks, baseline), _ = reference[side]
        require(history == (ticks[offset:offset+count], baseline), "serial disagreement")
        require(rows[-1][-1] == doc["checkpoint"], "file disagreement")
    for row, ref in zip(counts, reference[side][1][offset:offset+count]):
        require(row[:2] == ref[:2] and row[2] == row[3], "lost cells or pending registers")
    if mode == "restart":
        require((total, pending) == (64, 32), "pending ledger")
    endpoints[mode] = doc["checkpoint"]
