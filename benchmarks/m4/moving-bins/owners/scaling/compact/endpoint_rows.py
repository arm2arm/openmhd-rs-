"""Audit mixed-tick endpoint publication against the earlier clipping transport."""
from copy import deepcopy
from compare_checkpoints import require


def ledger(doc):
    case = doc["case"]
    size, mode, n = case["ranks"], case["mode"], case["side"]**3
    count, offset = {"prefix": (2, 0), "restart": (14, 2)}.get(mode, (16, 0))
    ticks = [i for i in range(1, count+1) if (i+offset) % 4 and n == 64 and mode != "serial"]
    repeat = mode == "trial" and size in (3, 8)
    totals = {t: [] for t in ticks}
    charges = []
    require(len(doc["ranks"]) == size, "producer inventory")
    for rank, record in enumerate(doc["ranks"]):
        def read(token):
            return [s.split() for s in record["diagnostics"] if s.startswith(token+" ")]
        rows, drifts, sweeps = read("PAIRING"), read("DRIFT"), read("SWEEPS")
        require(len(rows) == len(ticks), "pairing coverage")
        work = traffic = 0
        for t, row in zip(ticks, rows, strict=True):
            require(row[:3] == ["PAIRING", str(rank), str(t)] and len(row) == 14, "pairing clock")
            fields = list(map(int, row[3:]))
            require(min(fields) >= 0, "negative pairing counts")
            (owned, kept, ghosts, wire, moments, faces, published, imported,
             retry, clips, local) = fields
            require(0 < owned == int(drifts[t-1][3]) < n, "pairing owners")
            require(faces <= kept == int(sweeps[t-1][3]), "paired incident faces")
            require(ghosts <= n-owned and wire >= 8*(size-1)+16*ghosts, "clip imports")
            # This particular 4^3 directory includes all sites in the first
            # pass. A wider retry requires a separate traffic model.
            require(moments == 216*n and retry == 0, "moment or retry census")
            require(0 < local < clips and min(published, imported) > 0, "empty payload")
            totals[t].append((owned, faces, int(sweeps[t-1][5]), published, imported, clips, local))
            # One tile. Sealed summaries replace the previous global
            # certificates. Row wrappers cancel in that exchange.
            # Add the direct route, one retry vote per rank and the
            # independently framed metric publication. The two discarded
            # pre-migration ticks have the same decomposition as their replay.
            peers = size-1
            visits = 2 if repeat and t <= 2 else 1
            work += visits*(owned+1)
            summaries = 216*(n-owned)
            votes = (8+17+1)*peers
            metrics = 8*peers+17*(n-owned)+imported
            traffic += visits*(summaries+wire+votes+metrics-(clips-local))
        charges.append((work, traffic))
    for group in totals.values():
        sizes, produced, full, outgoing, incoming, clips, local = zip(*group, strict=True)
        require(sum(sizes) == n and set(full) == {sum(produced)}, "endpoint coverage")
        require(set(clips) == {sum(local)}, "certificate total")
        require(all(a+b == sum(outgoing) for a, b in zip(outgoing, incoming, strict=True)),
                "metric distribution")
    return charges


def equivalent(doc, candidate):
    """Preserve measured costs in the archive and check every difference on a copy."""
    result = deepcopy(doc)
    changes = ledger(doc) if candidate else None
    for rank, record in enumerate(result["ranks"]):
        rows = []
        costs = 0
        for line in record["diagnostics"]:
            if line.startswith("PAIRING "):
                require(candidate, "unexpected pairing")
                continue
            if line.startswith("SWEEPS "):
                row = line.split()
                require(len(row) == 7 and int(row[-1]) >= 0, "sweep clock")
                line = " ".join(row[:-1])
            if line.startswith("COST "):
                costs += 1
                row = line.split()
                require(len(row) == 6 and int(row[1]) == rank, "cost shape")
                if candidate:
                    work, received = changes[rank]
                    row[4] = str(int(row[4])-work)
                    row[5] = str(int(row[5])-received)
                    line = " ".join(row)
                    if "received" in result:
                        result["received"] -= received
            rows.append(line)
        require(costs == 1, "cost coverage")
        record["diagnostics"] = rows
    return result
