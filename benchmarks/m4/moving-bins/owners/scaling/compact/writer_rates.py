"""Audit one-writer rate blocks, owner clocks and measured transport changes."""
from copy import deepcopy

from compact_run import require
from stencil_open import entries, cost


def audit(before, after, offset=0, count=16, *, cells=64):
    """Check all ranks before stripping the changed packet counters for comparison."""
    left, right = deepcopy(before), deepcopy(after)
    ranks = len(left["ranks"])
    require(len(right["ranks"]) == ranks and ranks > 1, "rank inventory")
    ticks = range(1, count+1)
    closes = [t for t in ticks if (t+offset) % 4 == 0]
    coverage = {t: 0 for t in closes}
    total = [0, 0, 0]
    for i, (prior, trial) in enumerate(zip(left["ranks"], right["ranks"], strict=True)):
        a, b = prior["diagnostics"], trial["diagnostics"]
        accepted = entries(b, "ACCEPTED", i, closes)
        require(accepted == entries(a, "ACCEPTED", i, closes), "accepted cut")
        routes0 = entries(a, "ROUTE", i, ticks)
        routes1 = entries(b, "ROUTE", i, ticks)
        entries(a, "WRITERRATES", i, [])
        rates = entries(b, "WRITERRATES", i, closes)
        savings = work = 0
        for t in ticks:
            x, y = routes0[t], routes1[t]
            require(len(x) == len(y) == 8 and min(x+y) >= 0 and
                    x[:-2] == y[:-2] and x[-1] == y[-1], "route or output changed")
            delta = 0
            if t in rates:
                own, assembled, n, payload, meta = rates[t]
                require(n == cells and 0 <= own <= cells and
                        accepted[t] == [n, own, 120+176*own], "wrong producer cut")
                coverage[t] += own
                peers = ranks-1
                require(assembled == (n if i == 0 else 0), "rate replication")
                require(payload == (128*peers+64*(n-own) if i == 0 else 0),
                        "rate block coverage")
                require(meta == 200*peers, "summary bytes")
                # The packet exchange retains its vector header, replacing
                # each sealed rate by a single sealed summary per producer.
                # The direct route also exchanges one u64 size per peer.
                old = (200+17)*(n-own)
                fixed = meta+(17+8)*peers
                require(x[-2] >= old and y[-2] >= fixed+payload, "missing rate bytes")
                delta = old-fixed-payload
                work += own-1
                total[0] += old
                total[1] += fixed
                total[2] += payload
            require(x[-2]-y[-2] == delta, "step receive delta")
            savings += delta
        # The injected rollback on three and eight ranks precedes the
        # first close. It cannot change the measured rate traffic.
        require(cost(a, i)-cost(b, i) == savings, "total receive delta")
        def packets(lines):
            return int(next(l.split()[-2] for l in lines if l.startswith("COST ")))
        require(packets(a)-packets(b) == work, "packet count")
        for record in (prior, trial):
            kept = []
            for line in record["diagnostics"]:
                parts = line.split()
                if parts[0] == "WRITERRATES":
                    continue
                if parts[0] == "COST":
                    parts[-2:] = ["checked", "checked"]
                if parts[0] == "ROUTE":
                    parts[-2] = "checked"
                kept.append(" ".join(parts))
            record["diagnostics"] = kept
    require(all(n == cells for n in coverage.values()), "missing producer")
    return left, right, total
