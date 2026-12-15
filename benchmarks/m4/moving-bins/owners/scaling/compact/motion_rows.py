"""Account for the mixed-clock derivative rows before comparing solver histories."""
from copy import deepcopy
from compare_checkpoints import require


def ledger(doc):
    case = doc["case"]
    ranks, side, mode = case["ranks"], case["side"], case["mode"]
    count, offset = {"prefix": (2, 0), "restart": (14, 2)}.get(mode, (16, 0))
    ticks = [] if mode == "serial" else [t for t in range(1, count+1) if (t+offset) % 4]
    rolled_back = side == 4 and mode == "trial" and ranks in (3, 8)
    totals = {t: [0, 0, 0] for t in ticks}
    charges = []
    for rank, record in enumerate(doc["ranks"]):
        rows = [r.split() for r in record["diagnostics"] if r.startswith("SCALAR ")]
        require(len(rows) == len(ticks), "motion coverage")
        def measured(name):
            return {int(r[2]): list(map(int, r[3:])) for line in record["diagnostics"]
                    if (r := line.split())[0] == name}
        fields, sweeps = measured("FIELD"), measured("SWEEPS")
        work = received = 0
        for t, row in zip(ticks, rows, strict=True):
            require(row[:3] == ["SCALAR", str(rank), str(t)] and len(row) == 7, "motion clock")
            owned, sent, imported, faces = map(int, row[3:])
            n = side**3
            require(owned == fields[t][1] and 0 < owned < n, "motion owner")
            require(0 <= imported <= n-owned and 0 <= sent <= (ranks-1)*owned, "motion halo")
            incident, _, full, _ = sweeps[t]
            require(incident <= faces <= full, "motion faces")
            for i, value in enumerate((owned, sent, imported)):
                totals[t][i] += value
            # The two unprofiled advances precede the rejected migration.
            # Replay starts on the same cut. Both passes enter COST.
            visits = 2 if rolled_back and t <= 2 else 1
            work += visits*owned
            received += visits*32*(ranks-1+imported)
        charges.append((work, received))
    for owners, sent, imported in totals.values():
        require(owners == side**3 and sent == imported > 0, "motion balance")
    return charges


def equivalent(doc, candidate):
    """Keep archived counts intact. Remove only the new, independently charged traffic."""
    result = deepcopy(doc)
    changes = ledger(doc) if candidate else None
    for rank, record in enumerate(result["ranks"]):
        rows = []
        costs = 0
        for row in record["diagnostics"]:
            if row.startswith("SCALAR "):
                require(candidate, "unexpected motion")
                continue
            if row.startswith("SWEEPS "):
                parts = row.split()
                require(len(parts) == 7 and int(parts[-1]) >= 0, "sweep clock")
                row = " ".join(parts[:-1])
            if row.startswith("COST "):
                costs += 1
                parts = row.split()
                require(len(parts) == 6 and int(parts[1]) == rank, "cost shape")
                if candidate:
                    work, received = changes[rank]
                    parts[4] = str(int(parts[4])-work)
                    parts[5] = str(int(parts[5])-received)
                    row = " ".join(parts)
                    if "received" in result:
                        result["received"] -= received
            rows.append(row)
        require(costs == 1, "cost coverage")
        record["diagnostics"] = rows
    return result
