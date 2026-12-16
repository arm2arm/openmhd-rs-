"""Audit synchronized projection storage on mixed irregular Lloyd steps."""
import re

from compact_run import require
from compare_checkpoints import histories
from plane_rows import without_timing
from stencil_open import cost, entries


def fingerprints(lines, rank, closes):
    rows = [s.split() for s in lines if s.startswith("CLOSEMATRIX ")]
    require([r[1:3] for r in rows] == [[str(rank), str(t)] for t in closes],
            "CLOSEMATRIX clock")
    for row in rows:
        require(len(row) == 11 and re.fullmatch("[0-9a-f]{64}", row[-1]),
                "projection fingerprint")
    return {int(r[2]): (list(map(int, r[3:10])), r[-1]) for r in rows}


def audit(before, after):
    """Match dense and restricted runs including every owned row and transpose."""
    left, right = without_timing(before), without_timing(after)
    case = left["case"]
    require(case["mode"] == "prior" and right["case"] == dict(case, mode="trial"),
            "case pair")
    right["case"] = case
    ranks = case["ranks"]
    n = case["side"]**3
    require(ranks == len(left["ranks"]) == len(right["ranks"]) and ranks > 1, "rank count")
    require(left["checkpoint"] == right["checkpoint"], "output digest")
    ticks = range(1, 17)
    closes = [4, 8, 12, 16]
    opens = [5, 9, 13]
    totals = {t: [] for t in closes}
    # One exchange of the maximum diagonal per close. The transport counter
    # charges a size word, 17 framing bytes and one f64 per remote rank.
    extra = (8+17+8)*(ranks-1)
    for i, (prior, trial) in enumerate(zip(left["ranks"], right["ranks"], strict=True)):
        require(prior["trace"] == trial["trace"], "rank history")
        a, b = prior["diagnostics"], trial["diagnostics"]
        old, new = (fingerprints(lines, i, closes) for lines in (a, b))
        accepted = entries(b, "ACCEPTED", i, closes)
        gas = entries(b, "CLOSEGAS", i, closes)
        reopened = entries(b, "OPENMATRIX", i, opens)
        for t in closes:
            (dense, scale, owner, linear, fits, rows, cols), key = old[t]
            (local, size, own, kept, faces, row, col), saved = new[t]
            require(key == saved, "retained coefficients")
            require((scale, size, owner) == (n, n, own) and
                    accepted[t] == [n, own, 120+176*own] and gas[t][:2] == [n, own] and
                    gas[t][-1] == own, "closing ownership")
            require(dense == 0 and local == 1 and rows == cols > 0 and
                    0 <= row <= rows and 0 <= col <= cols, "projection storage")
            require(0 <= own <= kept <= linear == n and 0 <= faces <= fits <= n and
                    faces <= kept, "linear and flux fits")
            if t+1 in reopened:
                reuse, r, c, remote, peers, sent, received, size = reopened[t+1]
                require((reuse, r, c) == (1, row, col) and 0 <= remote <= c and
                        0 <= peers < ranks and sent == received == size == 0, "opening reuse")
            totals[t].append((own, rows, row, col, kept, faces, fits))
        routes0, routes1 = (entries(lines, "ROUTE", i, ticks) for lines in (a, b))
        for t in ticks:
            x, y = routes0[t], routes1[t]
            require(len(x) == len(y) == 8 and min(x+y) >= 0 and
                    x[:-2] == y[:-2] and x[-1] == y[-1], "route or output changed")
            require(y[-2]-x[-2] == (extra if t in closes else 0), "step receive delta")
        require(cost(b, i)-cost(a, i) == len(closes)*extra, "total receive delta")

        def work(lines):
            return int(next(l.split()[-2] for l in lines if l.startswith("COST ")))

        require(work(b)-work(a) == len(closes), "work count")
        for record, marks in ((prior, old), (trial, new)):
            lines = record["diagnostics"]
            linear = entries(lines, "LINEAR", i, ticks)
            matrix = entries(lines, "MATRIX", i, ticks)
            for t, (cut, _) in marks.items():
                flag, _, _, kept, faces, row, col = cut
                require(linear[t] == [flag, kept] and matrix[t] == [flag, row, col, faces],
                        "inventory mismatch")
            kept = []
            for line in lines:
                fields = line.split()
                if fields[0] == "CLOSEMATRIX" or (
                        fields[0] in ("LINEAR", "MATRIX") and int(fields[2]) in closes):
                    continue
                if fields[0] == "COST":
                    fields[-2:] = ["checked", "checked"]
                if fields[0] == "ROUTE":
                    fields[-2] = "checked"
                kept.append(" ".join(fields))
            record["diagnostics"] = kept
    for slices in totals.values():
        own, dense, rows, cols, _, _, _ = zip(*slices, strict=True)
        require(sum(own) == n and len(set(dense)) == 1 and
                sum(rows) == sum(cols) == dense[0], "global row coverage")
    histories(left, right)
    return totals
