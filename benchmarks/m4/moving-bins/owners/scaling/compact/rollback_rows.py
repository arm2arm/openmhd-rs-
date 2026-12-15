"""Audit the opening owner cut, pending recovery and single-writer transport."""
from gas_rows import census as gas_census
from run import require


def backup(doc):
    case = doc["case"]
    mode, size, n = case["mode"], case["ranks"], case["side"]**3
    count = {"restart": 14, "prefix": 2}.get(mode, 16)
    offset = 2 if mode == "restart" else 0
    ticks = range(1, count+1)
    mixed = [t for t in ticks if (t+offset) % 4]
    local = mode != "control"
    reject = mode == "trial" and case["side"] == 4 and size in (3, 8)
    require(len(doc["ranks"]) == size and size > 1, "rollback ranks")
    total = [0]*size
    rejected = []
    peak = 0 if local else n
    largest = 0
    for rank, record in enumerate(doc["ranks"]):
        def read(name):
            return [list(map(int, s.split()[1:])) for s in record["diagnostics"]
                    if s.startswith(name+" ")]

        restored = read("RESTORED")
        require(len(restored) == int(reject), "rejection clock")
        if reject:
            row, = restored
            require(len(row) == 5 and row[0] == rank and min(row) >= 0
                    and row[4] <= min(row[1], row[2]), "rejected transfer")
            rejected.append(row)
        writers = read("WRITE")
        require([v[:3] for v in writers] == [[rank, t, size-1 if t % 2 else 0] for t in ticks],
                "checkpoint writer")
        backups = read("BACKUP")
        require([v[:2] for v in backups] == ([[rank, t] for t in mixed] if local else []),
                "backup clock")
        if not local:
            continue
        trace = [s.split() for s in record["trace"] if s.startswith("TICK ")]
        require(len(trace) == count, "backup trace")
        held = None
        for row in backups:
            _, t, global_rows, rows, length = row
            require(global_rows == n and 0 <= rows <= n and length == 120+176*rows, "sealed block")
            if (t+offset) % 4 == 1:
                held = int(trace[t-1][3])
            if held is None:  # Restart enters with a freshly distributed pending window.
                held = rows
            require(held == rows, "opening cut changed")
            peak = max(peak, rows)
            largest = max(largest, length)
            total[rank] += 8*(size-1)
            writer = writers[t-1][2]
            if rank != writer:
                total[writer] += length
    if local:
        inventory = [[int(s.split()[4]) for s in r["diagnostics"] if s.startswith("BACKUP ")]
                     for r in doc["ranks"]]
        require(all(sum(row) == n for row in zip(*inventory, strict=True)), "opening coverage")
    if reject:
        _, waiting, sent, received, pending = map(sum, zip(*rejected, strict=True))
        require(waiting == n//2 and sent == received and pending > 0, "missing pending migration")
    return dict(max_rows=peak, max_bytes=largest, received=total, mixed=len(mixed))


def census(doc):
    case = doc["case"]
    other = dict(case, mode="trial") if case["mode"] == "control" else case
    return dict(backup(doc), gas=gas_census(dict(doc, case=other)))


def compare(old, new, size, before, after):
    require(old["gas"] == new["gas"] and old["mixed"] == new["mixed"], "gas fold changed")
    require(old["received"] == [0]*size and len(new["received"]) == size, "rank inventory")
    require(after-before == sum(new["received"]), "rollback writer traffic")
