"""Audit one ordered reviewer per clipping tile, including the refused prefix."""
from copy import deepcopy

from compare_checkpoints import require


def verify(n, owned, imported, reviews):
    """Return original all-gather bytes and the new exchange charges by rank."""
    size = len(owned)
    tiles = (n+511)//512
    require(len(imported) == len(reviews) == size > 0 and sum(owned) == n,
            "review cut")
    require(all(len(row) == 6 and all(type(v) is int and v >= 0 for v in row)
                for row in reviews), "review counters")
    require(sum(v[0] for v in reviews) == tiles and sum(v[1] for v in reviews) == n,
            "review coverage")
    before, after = [], []
    for rank, (cells, clips, row) in enumerate(zip(owned, imported, reviews, strict=True)):
        count, checked, full, proof, replies, measured = row
        require(0 <= cells <= n and 0 <= clips <= n-cells and count <= cells
                and checked == count * min(n, 512) and checked-full <= cells
                and (count == 0) == (checked == full == 0), "review owner")
        require(0 <= full <= min(n-cells, checked-count) and proof <= clips <= proof+full,
                "review deliveries")
        require(replies <= min(tiles, cells)*(size-1), "review receipts")
        if tiles == 1:
            winner = owned.index(max(owned))
            require(count == int(rank == winner) and full == count*(n-cells)
                    and proof == (0 if count else clips), "single tile reviewer")
            require(replies >= int(cells > 0 and not count), "missing receipt")
        # Previous MPI packets have an 8 B row count, then 17 B of framing
        # and a sealed 216 B summary per row. The new direct exchanges have
        # two 8 B size words per peer and a 32 B digest for each receipt.
        old = 8*tiles*(size-1) + (216+17)*(n-cells)
        new = 24*tiles*(size-1) + (216+16)*full + (64+16)*proof
        new += 32*replies + (17+168)*(tiles-count)
        require(new == measured, "review byte charge")
        before.append(old)
        after.append(new)
    return before, after


def compare(left, right):
    """Convert recorded costs back to the old counter definition for comparison."""
    left, right = deepcopy(left), deepcopy(right)
    size = right["case"]["ranks"]
    n = right["case"]["side"]**3
    repeat = right["case"]["mode"] == "trial" and size in (3, 8)
    ticks = {}
    require(len(left["ranks"]) == len(right["ranks"]) == size, "rank count")

    def get(row, tag):
        return [s.split() for s in row["diagnostics"] if s.startswith(tag+" ")]

    for rank, (a, b) in enumerate(zip(left["ranks"], right["ranks"], strict=True)):
        pairs = get(b, "PAIRING")
        require(pairs == get(a, "PAIRING") and get(a, "TENSORS") == get(b, "TENSORS"),
                "clipping or surface route")
        rows = get(b, "REVIEWS")
        require(len(rows) == len(pairs) and not get(a, "REVIEWS"), "review timing coverage")
        for p, r in zip(pairs, rows, strict=True):
            require(len(p) == 14 and len(r) == 9 and p[1:3] == r[1:3] and int(r[1]) == rank,
                    "review clock")
            require(int(p[7]) == 216*n and int(p[11]) == 0, "logical summary or halo retry")
            group = ticks.setdefault(int(r[2]), [])
            require(len(group) == rank, "duplicated or missing review")
            group.append((int(p[3]), int(p[5]), list(map(int, r[3:]))))
        for doc in (a, b):
            lines = []
            for line in doc["diagnostics"]:
                parts = line.split()
                if parts[0] == "REVIEWS":
                    continue
                if parts[0] == "SWEEPS":
                    require(len(parts) == 7 and int(parts[-1]) >= 0, "sweep clock")
                    line = " ".join(parts[:-1])
                lines.append(line)
            doc["diagnostics"] = lines

    work = [0]*size
    traffic = [0]*size
    for tick, group in ticks.items():
        require(len(group) == size, "missing review rank")
        owned, clips, rows = zip(*group, strict=True)
        old, new = verify(n, owned, clips, rows)
        visits = 2 if repeat and tick <= 2 else 1
        for r in range(size):
            # MPI counted one computed row per assigned clip. Only the
            # reviewer now supplies a result row to the global exchange.
            work[r] += visits*(owned[r]-rows[r][0])
            traffic[r] += visits*(old[r]-new[r])
    for r, record in enumerate(right["ranks"]):
        cost, = get(record, "COST")
        pos = record["diagnostics"].index(" ".join(cost))
        cost[4] = str(int(cost[4])+work[r])
        cost[5] = str(int(cost[5])+traffic[r])
        record["diagnostics"][pos] = " ".join(cost)
    if "received" in right:
        right["received"] += sum(traffic)
    return left, right
