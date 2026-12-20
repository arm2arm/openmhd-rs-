"""Audit MPI gas ownership independently from the joint checkpoint comparison."""
import hashlib
import json
import math
import sys
from pathlib import Path


def require(ok, label):
    if not ok:
        raise ValueError(label)


def stage(raw):
    # DyadicClock3 uses the full 20-bit grid for widths 2^-20 and 2^-22.
    # For both, even the smallest quantum exceeds 2^-45 in code units.
    tick, remainder = divmod(raw, 1 << 18)
    require(not remainder and 1 <= tick <= 4, "off-grid owner clock")
    return tick


def segment(lines, ranks, begin, end):
    owners = []
    rollbacks = {}
    final = {}
    for line in lines:
        tag, *items = line.split()
        rank = int(items[0])
        require(0 <= rank < ranks, "rank")
        if tag == "ROLLBACK":
            require(rank not in rollbacks and list(map(int, items[1:])) == [begin, 2],
                    "late rejection")
            rollbacks[rank] = True
        elif tag == "JOINT":
            require(rank not in final and len(items) == 11, "joint summary")
            size, steps, work, traffic, cells = map(int, items[1:6])
            pressure, gcl, budget = map(float, items[6:9])
            faces, windows = map(int, items[9:])
            require(size == ranks and steps == 4*(end-begin) and work > 0 and traffic > 0
                    and cells == 64 + end % 2 and faces > 0 and windows == end-begin
                    and 0 < pressure < math.inf and 0 <= gcl <= 1e-12
                    and 0 <= budget <= 1e-10, "gravity summary")
            final[rank] = (pressure, gcl, budget, faces)
        else:
            owners.append(line)
    require(len(rollbacks) == len(final) == ranks and len(set(final.values())) == 1,
            "collective endpoints")
    pressure, gcl, budget, faces = final[0]
    sizes = {i: 65 - i % 2 for i in range(begin, end)}
    return dict(**ledger(owners, ranks, sizes), pressure=pressure, gcl=gcl,
                budget=budget, faces=faces, late_rejections=len(rollbacks))


def ledger(lines, ranks, sizes):
    """Audit the four native events per window against an independent cell census."""
    rows = {}
    for line in lines:
        tag, *items = line.split()
        require(tag == "OWNER" and len(items) == 10, "owner format")
        rank, window, tick, due, local, pending, migrated, sent, posted, received = map(int, items)
        tick = stage(tick)
        key = window, tick, rank
        require(0 <= rank < ranks and window in sizes and key not in rows, "tick identity")
        require(0 <= local <= due and 0 <= pending <= sizes[window]
                and (tick != 4 or pending == 0), "gas ledger")
        require(migrated == int(tick == 2) and 0 <= posted <= min(sent, pending)
                and received >= 0 and (migrated or sent == received == 0), "migration timing")
        rows[key] = (due, local, pending, sent, posted, received)
    require(len(rows) == len(sizes)*4*ranks, "rank coverage")
    commits = [0]*ranks
    windows = []
    for window, cells in sorted(sizes.items()):
        counts = []
        sent = pending = posted = 0
        for tick in range(1, 5):
            records = [rows[window, tick, rank] for rank in range(ranks)]
            due = records[0][0]
            require(all(r[0] == due for r in records) and sum(r[1] for r in records) == due,
                    "exactly one commit per due cell")
            require(sum(r[3] for r in records) == sum(r[5] for r in records), "send/receive")
            require(sum(r[2] for r in records) <= cells, "pending population")
            for rank, record in enumerate(records):
                commits[rank] += record[1]
            counts.append(due)
            if tick == 2:
                pending, sent, posted = [sum(r[i] for r in records) for i in (2, 3, 4)]
                require(0 < pending <= cells and 0 <= sent <= cells, "midpoint ledger")
        require(counts[0] == counts[2] == 0 and 0 < counts[1] < cells and counts[3] == cells,
                "two populated clock bins")
        windows.append(dict(window=window, due=counts, pending=pending, sent=sent,
                            sent_pending=posted))
    return dict(commits=commits, windows=windows)


def inspect(path):
    records = {}
    digests = {}
    for name in ("sp", "serial", "prefix", "direct", "restart"):
        root = path/name
        data = (root/"result").read_bytes()
        require(data and not (root/"err").read_bytes(), "missing or failed case")
        digests[name] = hashlib.sha256(data).hexdigest()
        if name in ("sp", "serial"):
            continue
        require(data == (path/("sp" if name == "prefix" else "serial")/"result").read_bytes(),
                "serial checkpoint mismatch")
        ranks, begin, end = {"prefix": (2, 0, 1), "direct": (4, 0, 4),
                             "restart": (4, 1, 4)}[name]
        records[name] = segment((root/"log").read_text().splitlines(), ranks, begin, end)
    direct = records["direct"]
    require(records["restart"]["windows"] == direct["windows"][1:], "continuation ledger")
    require(direct["faces"] == records["prefix"]["faces"] + records["restart"]["faces"],
            "face inventory after restart")
    require(sum(w["sent_pending"] for w in direct["windows"]) > 0, "no pending transfers")
    return dict(checkpoints=digests, segments=records)


if __name__ == "__main__":
    print(json.dumps(inspect(Path(sys.argv[1])), indent=2, allow_nan=False))
