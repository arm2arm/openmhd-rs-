"""Audit owner incidence storage against the previous rank-block protocol."""
from compare_checkpoints import histories, require
from plane_rows import without_timing
from stencil_open import cost, entries


def recover(doc):
    """Check all ranks, then remove only the new storage and traffic columns."""
    data = without_timing(doc)
    spec = data["case"]
    ranks, cells, mode = spec["ranks"], spec["side"] ** 3, spec["mode"]
    count = {"prefix": 2, "restart": 14}.get(mode, 16)
    ticks = range(1, count + 1)
    local = mode != "prior"
    extra = 16 if local else 0
    retry = mode in ("trial", "prior") and cells == 64 and ranks in (3, 8)
    require(mode in ("trial", "prior", "restart", "prefix") and
            len(data["ranks"]) == ranks > 1 and cells in (64, 512), "owner case")
    totals = {t: [0] * 6 for t in ticks}
    widths = set()
    for i, record in enumerate(data["ranks"]):
        log = record["diagnostics"]
        cost(log, i)
        require(sum(s.startswith("RESTORED ") for s in log) == int(retry), "retry")
        blocks = entries(log, "BLOCKS", i, ticks)
        pairs = entries(log, "PAIRING", i, ticks)
        planes = entries(log, "PLANES", i, ticks)
        routes = entries(log, "ROUTE", i, ticks)
        storage = entries(log, "INCIDENCES", i, ticks)
        traffic = 0
        delta = {}
        for t in ticks:
            require(blocks[t] == [1, ranks - 1, 0, 0], "block count or distance")
            require(len(pairs[t]) == 11 and min(pairs[t]) >= 0, "clipping row")
            owned, incident, _, _, _, faces, sent, got, *_ = pairs[t]
            total, produced, remote = planes[t]
            require(0 < owned < cells and faces == produced <= incident <= total and
                    total == produced + remote, "face inventory")
            lists, sides, slots, width = storage[t]
            widths.add(width)
            require(lists == (owned if local else cells), "cell list count")
            require((incident <= sides <= 2 * incident if local else sides == 2 * total)
                    and 4 * lists <= sides <= slots and width > 0, "incidence coverage")
            expected = 192 + 97 * owned + 41 * produced
            received = 192 * (ranks - 1) + 97 * (cells - owned) + 41 * remote
            more = extra * (cells - owned)
            require(sent == expected + extra * owned and got == received + more,
                    "block publication")
            require(len(routes[t]) == 8 and min(routes[t]) >= 0 and
                    routes[t][-2] >= got, "route")
            delta[t] = expected, received, more
            traffic += more * (2 if retry and t <= 2 else 1)
            for j, v in enumerate([owned, produced, total, lists, sides, slots * width]):
                totals[t][j] += v
        clean = []
        for line in log:
            row = line.split()
            if row[0] == "INCIDENCES":
                continue
            if row[0] == "PAIRING":
                row[9:11] = map(str, delta[int(row[2])][:2])
            elif row[0] == "ROUTE":
                row[-2] = str(int(row[-2]) - delta[int(row[2])][2])
            elif row[0] == "COST":
                row[-1] = str(int(row[-1]) - traffic)
            clean.append(" ".join(row))
        record["diagnostics"] = clean
    copies = 1 if local else ranks
    require(len(widths) == 1, "side width")
    for owned, faces, replicas, lists, sides, _ in totals.values():
        require(owned == cells and faces * ranks == replicas and
                lists == copies * cells and sides == copies * 2 * faces,
                "global incidence coverage")
    return data, [v[-1] for v in totals.values()]


def audit(before, after):
    """Prove the old allocation equals one full copy per rank at every tick."""
    left, old_bytes = recover(before)
    right, new_bytes = recover(after)
    require(left["case"]["mode"] == "prior" and
            right["case"] == dict(left["case"], mode="trial"), "case pair")
    require(left["checkpoint"] == right["checkpoint"], "final checkpoint")
    right["case"] = left["case"]
    require(old_bytes == [v * left["case"]["ranks"] for v in new_bytes], "allocated bytes")
    for i, (a, b) in enumerate(zip(left["ranks"], right["ranks"], strict=True)):
        require(a["trace"] == b["trace"], "rank history or intermediate checkpoint")
        require(cost(a["diagnostics"], i) == cost(b["diagnostics"], i), "receive total")
    histories(left, right)
