"""Audit the synchronized owner curl against the all-cell reference."""
from compact_run import require
from compare_checkpoints import histories
from plane_rows import without_timing
from stencil_open import cost, entries


def work(lines):
    return int(next(line.split()[-2] for line in lines if line.startswith("COST ")))


def audit(before, after):
    """Check motion and transpose exchanges and retain all other diagnostics."""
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
    interior = [t for t in ticks if t not in closes]
    counts = {t: [] for t in closes}
    changed = ("CLOSECURL", "SCALAR", "FITS", "MOMENTS", "COLUMNS")
    for i, (prior, trial) in enumerate(zip(left["ranks"], right["ranks"], strict=True)):
        require(prior["trace"] == trial["trace"], "rank history")
        a, b = prior["diagnostics"], trial["diagnostics"]
        entries(a, "CLOSECURL", i, [])
        curl = entries(b, "CLOSECURL", i, closes)
        motion0 = entries(a, "SCALAR", i, interior)
        motion1 = entries(b, "SCALAR", i, ticks)
        inputs = entries(b, "INPUTS", i, [4, 5, 8, 9, 12, 13, 16])
        sync = entries(b, "SYNCROWS", i, closes)
        support = entries(b, "SUPPORTS", i, ticks)
        columns0, columns1 = (entries(lines, "COLUMNS", i, ticks) for lines in (a, b))
        moments0, moments1 = (entries(lines, "MOMENTS", i, ticks) for lines in (a, b))
        fits0, fits1 = (entries(lines, "FITS", i, ticks) for lines in (a, b))
        routes0, routes1 = (entries(lines, "ROUTE", i, ticks) for lines in (a, b))
        total_bytes, total_work = 0, 0
        for t in ticks:
            x, y = routes0[t], routes1[t]
            require(len(x) == len(y) == 8 and min(x+y) >= 0 and
                    x[:-2] == y[:-2] and x[-1] == y[-1], "route or output changed")
            delta = 0
            if t not in closes:
                require(all(u[t] == v[t] for u, v in ((motion0, motion1), (fits0, fits1),
                            (moments0, moments1), (columns0, columns1))), "interior changed")
            else:
                size, own, raw, held, sent, got = curl[t]
                require(size == n and sync[t] == [1, own, n] and inputs[t][:2] == [n, own],
                        "closing ownership")
                mode, fits = fits1[t]
                require(fits0[t] == [0, n] and mode == 1 and
                        0 < own <= inputs[t][5] <= fits <= n and fits <= held <= raw, "local fits")
                require((held == raw) == (fits == n), "fit samples")
                here, other, total, full = moments0[t]
                require(0 < here < full and here+other == total == full and
                        support[t][:2] == [1, here] and support[t][-1] == full and
                        moments1[t] == [here, 0, here, full], "incident moments")
                out, taken, payload = columns1[t]
                peers = ranks-1
                require(sent == got == peers and min(out, taken) > 0 and
                        columns0[t] == [0, 0, 0] and payload == 24*taken+176*got,
                        "transpose packets")
                cells, give, receive, faces = motion1[t]
                require(cells == own and 0 < give <= own*peers and 0 < receive <= n-own and
                        here <= faces <= full, "motion samples")
                # These fixtures keep their contact graph and decomposition
                # throughout a window. The preceding drift provides a separate
                # measurement of the same four cuts without a closing proof.
                require(all(d[t] == d[t-1] for d in (fits1, moments1, columns1, motion1)),
                        "preceding drift")
                # Each direct exchange adds one length word per remote rank.
                # The two halos share the same graph. Each adds a plan digest
                # per peer. Each imported cell sends four motion values and
                # three components of the unprojected potential rate.
                delta = payload + (3*8+2*32)*peers + 7*8*receive + 2*32*got
                total_work += 2*own
                counts[t].append((n, fits, raw, held, full, here, taken, payload, receive, got,
                                  own, out, give, sent))
            require(y[-2]-x[-2] == delta, "step receive delta")
            total_bytes += delta
        require(cost(b, i)-cost(a, i) == total_bytes, "total receive delta")
        require(work(b)-work(a) == total_work, "work count")
        for record in (prior, trial):
            kept = []
            for line in record["diagnostics"]:
                parts = line.split()
                if parts[0] in changed and int(parts[2]) in closes:
                    continue
                if parts[0] == "COST":
                    parts[-2:] = ["checked", "checked"]
                if parts[0] == "ROUTE":
                    parts[-2] = "checked"
                kept.append(" ".join(parts))
            record["diagnostics"] = kept
    totals = {}
    for tick, rows in counts.items():
        require(len(rows) == ranks and len({(r[2], r[4]) for r in rows}) == 1, "global catalogue")
        values = tuple(map(sum, zip(*rows, strict=True)))
        require(values[10] == n, "owner coverage")
        require(values[6] == values[11] and values[8:10] == values[12:], "unbalanced transfers")
        totals[tick] = values[:10]
    histories(left, right)
    return totals
