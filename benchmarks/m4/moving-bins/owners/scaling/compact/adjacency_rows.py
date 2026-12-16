"""Audit transport neighbourhoods after fitting and after sparse reopening."""
from compare_checkpoints import histories, require
from plane_rows import without_timing
from stencil_open import cost, entries


def recover(doc):
    """Check all per-rank inventories, then drop only the two extra log records."""
    data = without_timing(doc)
    spec = data["case"]
    ranks, cells, mode = spec["ranks"], spec["side"] ** 3, spec["mode"]
    count = {"prefix": 2, "restart": 14}.get(mode, 16)
    ticks = range(1, count+1)
    offset = 2 if mode == "restart" else 0
    reopen = [t for t in ticks if t+offset in (5, 9, 13)]
    compact = mode != "prior"
    require(mode in ("trial", "prior", "restart", "prefix") and
            len(data["ranks"]) == ranks > 1 and cells in (64, 512), "operator case")
    totals = {t: [0]*6 for t in ticks}
    widths = set()
    for i, record in enumerate(data["ranks"]):
        log = record["diagnostics"]
        cost(log, i)
        planes = entries(log, "PLANES", i, ticks)
        local = entries(log, "INCIDENCES", i, ticks)
        linear = entries(log, "LINEAR", i, ticks)
        fits = entries(log, "FITS", i, ticks)
        storage = entries(log, "ADJACENCY", i, ticks)
        refresh = entries(log, "OPENADJ", i, reopen)
        entries(log, "OPENROWS", i, reopen)
        for t in ticks:
            count, sides, capacity, width, rebuilt = storage[t]
            total, produced, remote = planes[t]
            owned, kept, _, _ = local[t]
            require(rebuilt == 0, "unexpected full recovery")
            widths.add(width)
            require(width > 0 and 4*count <= sides <= 2*total and total == produced+remote,
                    "operator sides")
            require(linear[t][0] == fits[t][0] == 1 and
                    0 < owned <= linear[t][1] <= fits[t][1] <= cells, "operator fits")
            if compact:
                require(linear[t][1] <= count <= fits[t][1], "operator rows")
                require(kept <= sides == capacity, "compact allocation")
            else:
                require((count, sides) == (cells, 2*total) and sides <= capacity,
                        "dense allocation")
            if t in refresh:
                require(refresh[t] == storage[t-1], "reopened ownership")
            for j, v in enumerate([owned, produced, total, count, sides, capacity*width]):
                totals[t][j] += v
        record["diagnostics"] = [s for s in log if not s.startswith(("ADJACENCY ", "OPENADJ "))]
    require(len(widths) == 1, "operator slot width")
    for owned, faces, replicas, count, sides, _ in totals.values():
        require(owned == cells and faces*ranks == replicas and cells <= count <= cells*ranks
                and 2*faces <= sides <= 2*replicas, "global adjacency coverage")
    return data, [row[3:] for row in totals.values()], widths.pop()


def audit(before, after):
    """All updates and received bytes must match including rejected trials."""
    left, dense, width = recover(before)
    right, local, new_width = recover(after)
    require(width == new_width, "changed slot width")
    require(left["case"]["mode"] == "prior" and
            right["case"] == dict(left["case"], mode="trial"), "case pair")
    require(left["checkpoint"] == right["checkpoint"], "final checkpoint")
    right["case"] = left["case"]
    for a, b in zip(dense, local, strict=True):
        require(all(x >= y for x, y in zip(a, b, strict=True)), "increased allocation")
    for i, (a, b) in enumerate(zip(left["ranks"], right["ranks"], strict=True)):
        require(a["trace"] == b["trace"], "rank history or intermediate checkpoint")
        require(cost(a["diagnostics"], i) == cost(b["diagnostics"], i), "receive total")
    histories(left, right)
