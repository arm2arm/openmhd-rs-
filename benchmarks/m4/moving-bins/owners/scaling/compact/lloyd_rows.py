"""Audit one-writer Lloyd face coverage and map the charges to the prior route."""
from copy import deepcopy

from compact_run import require


def close_traffic(doc):
    """Return received-byte changes relative to the replicated face gather."""
    case = doc["case"]
    mode, ranks = case["mode"], case["ranks"]
    offset = 2 if mode == "restart" else 0
    count = {"restart": 14, "prefix": 2}.get(mode, 16)
    enabled = mode not in ("control", "serial") and case["side"] == 4
    steps = [t for t in range(1, count + 1) if enabled and (t + offset) % 4 == 0]
    records = []
    require(len(doc["ranks"]) == ranks, "Lloyd rank count")
    for rank, record in enumerate(doc["ranks"]):
        rows = [list(map(int, line.split()[1:])) for line in record["diagnostics"]
                if line.startswith("LLOYDFLUX ")]
        require([v[:2] for v in rows] == [[rank, t] for t in steps], "Lloyd clock")
        events = [s.split() for s in record["trace"] if s.startswith("TICK ")]
        require(len(events) == count, "Lloyd trace")
        for row in rows:
            require(len(row) == 6 and row[4] == int(events[row[1] - 1][12]),
                    "committed face count")
        records.append(rows)

    difference = [0] * ranks
    for group in zip(*records, strict=True):
        total = group[0][4]
        require(total > 0 and sum(v[2] for v in group) == total, "left ownership")
        for rank, _, own, remote, n, received in group:
            require(0 <= own <= total and n == total, "face count")
            require(remote == (total - own if rank == 0 else 0), "Lloyd destination")
            expected = 120 * (ranks - 1) + 72 * remote if rank == 0 else 0
            require(received == expected, "sealed block bytes")
            # Two size words per peer and one framed 144-byte receipt from rank zero.
            charged = received + 16 * (ranks - 1) + 161 * (rank != 0)
            difference[rank] += charged - 72 * (total - own)
    return difference


def normalize(record, enabled):
    """Remove only the verified route costs and variable sweep duration."""
    doc = deepcopy(record)
    traffic = close_traffic(doc) if enabled else [0] * len(doc["ranks"])
    for rank, report in enumerate(doc["ranks"]):
        source = report["diagnostics"]
        closes = sum(line.startswith("LLOYDFLUX ") for line in source)
        require(enabled or closes == 0, "unexpected Lloyd data")
        lines = []
        for line in source:
            words = line.split()
            if words[0] == "LLOYDFLUX":
                continue
            if words[0] == "SWEEPS":
                require(len(words) == 7 and int(words[-1]) >= 0, "sweep duration")
                line = " ".join(words[:-1])
            if words[0] == "COST":
                require(len(words) == 6 and int(words[1]) == rank, "charge rank")
                words[4] = str(int(words[4]) - closes * (rank == 0))
                words[5] = str(int(words[5]) - traffic[rank])
                line = " ".join(words)
            lines.append(line)
        report["diagnostics"] = lines
    if "received" in doc:
        doc["received"] -= sum(traffic)
    return doc
