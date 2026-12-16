"""Audit gas delivery and restart accounting for the four-rank Lloyd pairs."""
from copy import deepcopy

from compact_run import require
from stencil_open import entries, cost


def audit(before, after, *, cells=64):
    """Check all four closes before comparing unchanged physics and work."""
    left, right = deepcopy(before), deepcopy(after)
    ranks = len(left["ranks"])
    require(len(right["ranks"]) == ranks == 4 and cells in (64, 512), "rank inventory")
    ticks = range(1, 17)
    closes = [4, 8, 12, 16]
    opens = [5, 9, 13]
    coverage = {t: [0]*5 for t in closes}
    total = [0, 0, 0]
    peers = ranks-1
    # Totals (11 doubles), then the occupied 4^3 auxiliary grid (4 per
    # corner). Each message has a 64-byte seal, 40-byte stamp with
    # length, grid and link indices, and one MPI status word.
    fold = 2*(64+40+16+8) + 8*(11+4*4**3)
    # Three ordered digest vectors, one direct exchange size per peer
    # and one return receipt per non-empty directed subscription.
    overhead = peers*(3*(8+17+32)+8)
    echo = 64+4*8+40
    for i, (prior, trial) in enumerate(zip(left["ranks"], right["ranks"], strict=True)):
        a, b = prior["diagnostics"], trial["diagnostics"]
        accepted = entries(b, "ACCEPTED", i, closes)
        require(accepted == entries(a, "ACCEPTED", i, closes), "accepted cut")
        rates = entries(b, "WRITERRATES", i, closes)
        require(rates == entries(a, "WRITERRATES", i, closes), "writer rates")
        halos = entries(b, "OPENROWS", i, opens)
        require(halos == entries(a, "OPENROWS", i, opens), "opening rows")
        entries(a, "CLOSEGAS", i, [])
        closing = entries(b, "CLOSEGAS", i, closes)
        routes0 = entries(a, "ROUTE", i, ticks)
        routes1 = entries(b, "ROUTE", i, ticks)
        changed = work = 0
        for t in ticks:
            x, y = routes0[t], routes1[t]
            require(len(x) == len(y) == 8 and min(x+y) >= 0 and
                    x[:-2] == y[:-2] and x[-1] == y[-1], "route or output changed")
            delta = y[-2]-x[-2]
            if t not in closing:
                require(delta == 0, "step receive delta")
                continue
            n, own, gas, review, union, serialized = closing[t]
            require(n == cells and 0 < own < n and
                    accepted[t] == [n, own, 120+176*own] and rates[t][0] == own,
                    "wrong producer cut")
            require(serialized == own, "native rows")
            require(review == cells//ranks, "review interval")
            require(own <= gas <= union <= n and max(gas, review) <= union <= gas+review,
                    "gas subscriptions")
            if t+1 in halos:
                require(halos[t+1][:3] == [n, own, gas], "gas halo on reopen")
            # Five conserved components left the all-gather. Each remote
            # subscription needs those five, its ordinal and the tick.
            old = 40*(n-own)
            rows = 56*(union-own)
            # All other ranks subscribe in these placements. The first
            # and last reviewer receive one copy, each middle rank two.
            extra = overhead+peers*echo
            links, remainder = divmod(delta+old-rows-extra, fold)
            require(remainder == 0 and links in (1, 2), "step receive delta")
            require(x[-2] >= old and y[-2] >= rows+extra+fold*links, "missing gas bytes")
            changed += delta
            work += own+3+2  # halo rows, three owner digests and two fold steps
            total[0] += old
            total[1] += rows
            total[2] += extra+fold*links
            inventory = coverage[t]
            for j, v in enumerate([own, gas, union, serialized, links]):
                inventory[j] += v
        require(cost(b, i)-cost(a, i) == changed, "total receive delta")

        def packets(lines):
            return int(next(l.split()[-2] for l in lines if l.startswith("COST ")))

        require(packets(b)-packets(a) == work, "work count")
        for record in (prior, trial):
            kept = []
            for line in record["diagnostics"]:
                parts = line.split()
                if parts[0] == "CLOSEGAS":
                    continue
                if parts[0] == "COST":
                    parts[-2:] = ["checked", "checked"]
                if parts[0] == "ROUTE":
                    parts[-2] = "checked"
                kept.append(" ".join(parts))
            record["diagnostics"] = kept
    for own, gas, union, native, links in coverage.values():
        require(own == native == cells and links == 2*peers, "incomplete close")
    return left, right, total
