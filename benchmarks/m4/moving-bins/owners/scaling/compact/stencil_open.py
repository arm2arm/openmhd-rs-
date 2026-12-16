"""Audit mixed-window restaging against the previous all-rank exchange."""
import math
from copy import deepcopy

from compact_run import require


def entries(lines, kind, rank, ticks):
    found = [line.split() for line in lines if line.startswith(kind + " ")]
    require([row[1:3] for row in found] == [[str(rank), str(t)] for t in ticks], kind + " clock")
    return {int(row[2]): list(map(int, row[3:])) for row in found}


def cost(lines, rank):
    rows = [s.split() for s in lines if s.startswith("COST ")]
    require(len(rows) == 1 and len(rows[0]) == 6 and int(rows[0][1]) == rank, "cost record")
    row = rows[0]
    require(0 < float(row[2]) < math.inf and min(map(int, row[3:])) > 0, "cost values")
    return int(row[-1])


def audit(before, after, cells, offset=0, count=16):
    """Match ownership to the old and new cuts, checking each charged receive.

    Return copies limited to the quantities that must agree exactly. Compare
    those with compare_checkpoints.histories or the complete build checker.
    """
    left, right = deepcopy(before), deepcopy(after)
    ranks = len(left["ranks"])
    require(len(right["ranks"]) == ranks and ranks > 1, "rank count")
    ticks = range(1, count + 1)
    closes = [t for t in ticks if (t + offset) % 4 == 0]
    opens = [t+1 for t in closes if t < count]
    blocks, sparse, predictions = [], [], []
    for rank, (old, new) in enumerate(zip(left["ranks"], right["ranks"], strict=True)):
        a, b = old["diagnostics"], new["diagnostics"]
        accepted = entries(b, "ACCEPTED", rank, closes)
        require(accepted == entries(a, "ACCEPTED", rank, closes), "accepted cut")
        held = entries(b, "BACKUP", rank, [t for t in ticks if t not in closes])
        prior = entries(a, "RESUPPLY", rank, opens)
        halo = entries(b, "OPENROWS", rank, opens)
        entries(b, "RESUPPLY", rank, [])
        entries(a, "OPENROWS", rank, [])
        old_route = entries(a, "ROUTE", rank, ticks)
        new_route = entries(b, "ROUTE", rank, ticks)
        paired = entries(b, "PAIRING", rank, ticks)
        total_change = 0
        for t in ticks:
            x, y = old_route[t], new_route[t]
            require(len(x) == len(y) == 8 and min(x+y) >= 0, "route shape")
            require(x[:-2] == y[:-2] and x[-1] == y[-1], "route or output changed")
            require(t in opens or x == y, "traffic outside reopening")
            total_change += y[-2] - x[-2]
        require(cost(b, rank) - cost(a, rank) == total_change, "unexplained receive delta")
        for t in closes:
            n, own, size = accepted[t]
            require(n == cells and 0 <= own <= n and size == 120+176*own, "accepted size")
            require(paired[t][0] == own, "closing producer")
            if t == count:
                continue
            require(all(held[j] == accepted[t] for j in range(t+1, t+4)), "rollback moved")
            require(prior[t+1] == [n, own, (n-own)*72+(ranks-1)*48], "old parent bytes")
            m, local, gas, magnetic, received = halo[t+1]
            require(m == n and local == own and own <= gas <= magnetic <= n, "subscription inventory")
            require(received == (n-own)*8+(ranks-1)*112, "clock bytes")
            require(new_route[t+1][-2] >= received and old_route[t+1][-2] >= prior[t+1][-1],
                    "uncharged opening")
        blocks.append(accepted)
        sparse.append(halo)
        # Reopening now uses the closing ranks for the two Lloyd predictions.
        # The path proof remains on its original placement.
        for rec, local in ((old, False), (new, True)):
            kept, seen, per_rank = [], [], {}
            lloyd = []
            for line in rec["diagnostics"]:
                parts = line.split()
                if parts[0] in ("OPENROWS", "RESUPPLY", "COST"):
                    continue
                if parts[0] == "ROUTE" and int(parts[2]) in opens:
                    parts[-2] = "checked"
                if parts[0] == "WINDOW" and int(parts[2]) in opens:
                    t = int(parts[2])
                    own = int(parts[3])
                    require(len(parts) == 12 and int(parts[1]) == rank and int(parts[5]) == 2*cells,
                            "prediction work")
                    require(own == 2*(halo[t][1] if local else int(parts[4])),
                            "prediction placement")
                    per_rank[t] = own
                    seen.append(t)
                    parts[3] = "checked"
                if parts[0] == "LLOYD" and int(parts[2]) in opens:
                    t = int(parts[2])
                    require(len(parts) == 8 and int(parts[1]) == rank and
                            min(map(int, parts[3:])) >= 0 and int(parts[3]) == per_rank[t],
                            "Lloyd local work")
                    lloyd.append(t)
                    require(0 < int(parts[4]) <= int(parts[5]) and
                            int(parts[6]) < 2*cells and int(parts[7]) > 0,
                            "Lloyd incident faces or imports")
                    # Different ownership changes incident faces and the
                    # narrow directory. Global face count must match.
                    parts[3:5] = ["checked", "checked"]
                    parts[6:] = ["checked", "checked"]
                kept.append(" ".join(parts))
            require(seen == opens, "opening steps")
            if "case" in left:
                require(lloyd == opens, "Lloyd clock")
            predictions.append(per_rank)
            rec["diagnostics"] = kept
    for t in closes:
        require(sum(x[t][1] for x in blocks) == cells, "accepted coverage")
    for t in opens:
        for i in [0, 1]:
            require(sum(p[t] for p in predictions[i::2]) == 2*cells, "global prediction work")
    return left, right, sparse
