"""Audit indexed and compact projection packets on the same trajectory."""
from copy import deepcopy

from compact_run import require
from stencil_open import entries, cost


def audit(before, after, offset=0, count=16, *, indexed_report=False):
    """Check all per-rank messages and return histories with their common fields.

    Earlier builds lack the opening matrix counter. Derive their charge from
    the retained columns and check the measured per-tick route difference. The
    paired Slurm comparisons also record this counter on the indexed route.
    """
    left, right = deepcopy(before), deepcopy(after)
    ranks = len(left["ranks"])
    require(len(right["ranks"]) == ranks and ranks > 1, "rank inventory")
    ticks = range(1, count + 1)
    closes = [t for t in ticks if (t + offset) % 4 == 0]
    opens = [t + 1 for t in closes if t < count]
    drift = {t: [0, 0] for t in ticks}
    reuse = {t: [0, 0, 0, 0] for t in opens}
    total = [0, 0, 0]
    for i, (prior, trial) in enumerate(zip(left["ranks"], right["ranks"], strict=True)):
        a, b = prior["diagnostics"], trial["diagnostics"]
        cols0 = entries(a, "COLUMNS", i, ticks)
        cols1 = entries(b, "COLUMNS", i, ticks)
        routes0 = entries(a, "ROUTE", i, ticks)
        routes1 = entries(b, "ROUTE", i, ticks)
        old = entries(a, "OPENMATRIX", i, opens if indexed_report else [])
        new = entries(b, "OPENMATRIX", i, opens)
        require(entries(a, "OPENROWS", i, opens) == entries(b, "OPENROWS", i, opens),
                "opening ownership or halo")
        restored = [l for l in a if l.startswith("RESTORED ")]
        require(len(restored) == int(ranks in (3, 8) and count == 16), "rejection history")
        savings = []
        for t in ticks:
            x, y = routes0[t], routes1[t]
            require(len(x) == len(y) == 8 and min(x+y) >= 0 and
                    x[:-2] == y[:-2] and x[-1] == y[-1], "route or output changed")
            sent, received, raw = cols0[t]
            out, got, size = cols1[t]
            require([sent, received] == [out, got] and min(cols0[t]+cols1[t]) >= 0,
                    "coefficient count")
            peers, rem = divmod(raw-40*received, 136)
            require(rem == 0 and 0 <= peers < ranks and
                    size == 176*peers+24*got, "column length")
            require((t in closes and cols1[t] == [0]*3) or
                    (t not in closes and min(sent, got, peers) > 0), "drift coverage")
            drift[t][0] += sent
            drift[t][1] += got
            saved = raw-size
            total[0] += saved
            if t in opens:
                flag, rows, columns, remote, sources, sent, received, size = new[t]
                require(flag == 1 and [sent, received, size] == [0]*3,
                        "unnecessary opening exchange")
                require(0 < sources < ranks and sources <= remote <= columns and rows > 0,
                        "retained projection inventory")
                charge = 136*sources+40*remote
                if indexed_report:
                    require(len(old[t]) == 8 and old[t][0] == 0 and old[t][1:5] == new[t][1:5] and
                            old[t][6:] == [remote, charge] and old[t][5] > 0,
                            "indexed opening")
                    reuse[t][3] += old[t][5]
                reuse[t][0] += rows
                reuse[t][1] += columns
                reuse[t][2] += remote
                # Direct exchange also sends one u64 packet size per peer.
                charge += 8*(ranks-1)
                saved += charge
                total[1] += charge
            require(x[-2] >= raw and y[-2] >= cols1[t][-1] and
                    x[-2] - y[-2] == saved, "step receive delta")
            savings.append(saved)
        # Three- and eight-rank trials execute two mixed ticks before
        # explicit rejection. COST includes them, the per-tick log does not.
        extra = sum(savings[:2]) if restored else 0
        total[2] += extra
        require(cost(a, i)-cost(b, i) == sum(savings)+extra, "total receive delta")
        for record in (prior, trial):
            kept = []
            for line in record["diagnostics"]:
                parts = line.split()
                if parts[0] == "OPENMATRIX":
                    continue
                if parts[0] in ("COLUMNS", "COST"):
                    parts[-1] = "checked"
                if parts[0] == "ROUTE":
                    parts[-2] = "checked"
                kept.append(" ".join(parts))
            record["diagnostics"] = kept
    for sent, received in drift.values():
        require(sent == received, "missing drift coefficients")
    for rows, cols, remote, sent in reuse.values():
        require(rows == cols and (not indexed_report or sent == remote),
                "missing transpose coefficients")
    return left, right, total
