"""Replay the digest exchange and elimination of remote vertex arrays."""
from copy import deepcopy

from compare_checkpoints import require
import endpoint_rows


def exposure(doc, candidate):
    """Preserve raw receipts. Attribute all changed transport to measured rows."""
    size = doc["case"]["ranks"]
    repeat = doc["case"]["mode"] == "trial" and size in (3, 8)
    result = deepcopy(doc)
    direct = []
    measurements = []
    endpoint_rows.ledger(doc)
    for rank, record in enumerate(result["ranks"]):
        def read(name):
            return [r.split() for r in record["diagnostics"] if r.startswith(name+" ")]
        costs, = read("COST")
        pairs = read("PAIRING")
        polygons = read("POLYGONS")
        require(len(polygons) == (len(pairs) if candidate else 0), "resident inventory")
        swept = {int(r[2]): int(r[5]) for r in read("SWEEPS")}
        changed = 0
        peak = 0
        metrics = 0
        if candidate:
            for obs, pair in zip(polygons, pairs, strict=True):
                require(len(obs) == 6 and obs[1:3] == pair[1:3], "resident clock")
                t, local, total, received = map(int, obs[2:])
                require(0 < local == int(pair[4]) < total == swept[t], "resident census")
                peers = received-8*(size-1)
                require(peers % 32 == 0 and 0 < peers <= 32*(size-1), "peer digest traffic")
                visits = 2 if repeat and t <= 2 else 1
                changed += visits*received
                peak = max(peak, local)
        for row in pairs:
            t = int(row[2])
            visits = 2 if repeat and t <= 2 else 1
            metrics += visits*int(row[10])
        direct.append(changed)
        measurements.append((peak, metrics, changed))
        # The baseline also verifies summaries, retry votes, directed
        # certificate bytes and all other costs of ordered publication.
        lines = []
        for line in record["diagnostics"]:
            if line.startswith("POLYGONS "):
                continue
            if line.startswith("COST "):
                require(int(costs[1]) == rank and int(costs[5]) >= changed, "cost")
                costs[5] = str(int(costs[5])-changed)
                line = " ".join(costs)
            lines.append(line)
        record["diagnostics"] = lines
    if "received" in result:
        result["received"] -= sum(direct)
    return endpoint_rows.equivalent(result, True), measurements


def compare(left, right):
    before, base = exposure(left, False)
    after, trial = exposure(right, True)
    def fixed(rank):
        return [r[:9]+r[11:] for line in rank["diagnostics"]
                if (r := line.split())[0] == "PAIRING"]
    for a, b in zip(left["ranks"], right["ranks"], strict=True):
        require(fixed(a) == fixed(b), "modified clipping or routing")
    for (_, old, _), (peak, new, checks) in zip(base, trial, strict=True):
        if old:
            require(peak > 0 and 0 < new+checks < old, "metric payload reduction")
        else:
            require(peak == new == checks == 0, "unexpected transfer")
    return before, after
