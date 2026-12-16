"""Audit ownership changes, payloads and native output on irregular Lloyd clocks."""
from copy import deepcopy

from compact_run import require
from incident_clocks import events


def undo_parent(doc):
    """Check both cuts and express costs in the previous protocol for comparison."""
    old = deepcopy(doc)
    case = old["case"]
    size = case["ranks"]
    mode = case["mode"]
    count = {"restart": 14, "prefix": 2}.get(mode, 16)
    off = 2 if mode == "restart" else 0
    active = mode not in ("control", "serial") and case["side"] == 4
    ticks = range(1, count + 1)
    closes = [t for t in ticks if active and (t + off) % 4 == 0]
    starts = [t + 1 for t in closes if t < count]
    blocks, packets = [], []
    require(len(old["ranks"]) == size, "rank count")
    for rank, record in enumerate(old["ranks"]):
        blocks.append(events(record, rank, "ACCEPTED", closes))
        packets.append(events(record, rank, "RESUPPLY", starts))
    if not closes:
        return old
    # After the first mixed commit the forced migration driver checks
    # a second native image with the same writer. ROUTE ends before that
    # check, while COST includes both deliveries. Verify the triggering
    # exchanges independently of the reported byte counts.
    forced = mode == "trial" and size in (3, 8)
    moves = set()
    traces = [[s.split() for s in r["trace"] if s.startswith("TICK ")] for r in old["ranks"]]
    for t, group in enumerate(zip(*traces, strict=True), 1):
        sent, received = (sum(int(v[i]) for v in group) for i in (5, 6))
        require(sent == received and (sent > 0) == (forced and t % 4 == 2),
                "migration coverage")
        if sent:
            require(all(int(v[11]) > 0 for v in group), "uncommitted migration")
            moves.add(t)
    for t in closes:
        rows = [b[t] for b in blocks]
        require(all(len(r) == 3 and r[0] == 64 and 0 <= r[1] < 64 and r[2] == 120 + 176*r[1]
                    for r in rows) and sum(r[1] for r in rows) == 64, "accepted coverage")
    for rank, record in enumerate(old["ranks"]):
        saved = events(record, rank, "WRITE", ticks)
        backups = events(record, rank, "BACKUP", [t for t in ticks if t not in closes])
        route = events(record, rank, "ROUTE", ticks)
        owners = events(record, rank, "PAIRING", ticks)
        cells = [int(s.split()[3]) for s in record["trace"] if s.startswith("TICK ")]
        require(len(cells) == count, "opening clocks")
        original, output, advances = {}, {}, {}
        for t in closes:
            here = blocks[rank][t][1]
            require(owners[t][0] == here, "wrong closing share")
            writer = saved[t][0]
            require(writer == 0, "even writer")
            # At a common clock, send a length word per peer and the sealed
            # blocks to the writer. Explicit output is separate from advance.
            output[t] = 8*(size-1)
            if rank == writer:
                output[t] += sum(b[t][2] for i, b in enumerate(blocks) if i != rank)
            require(route[t][-1] >= output[t], "writer traffic")
            if t == count:
                continue
            opening = cells[t]
            require(opening == owners[t+1][0], "wrong opening share")
            for j in range(t + 1, t + 4):
                require(backups[j] == blocks[rank][t], "rollback changed prior ownership")
                require(saved[j][0] == (size-1 if j % 2 else 0), "wrong backup writer")
                # Previously the backup was split on the new opening cut.
                # Only the writer sees this change in inbound remote records.
                original[j] = [64, opening, 120 + 176*opening]
                if rank == saved[j][0]:
                    output[j] = 176*(opening - here)
            # Nine f64 words per remote row, a rank and digest per producer,
            # plus the transport count and one framed packet per other rank.
            payload = (64-here)*72 + (size-1)*48
            require(packets[rank][t+1] == [64, here, payload], "state exchange")
            advances[t+1] = payload + 25*(size-1)
            require(route[t+1][-2] >= advances[t+1], "advance traffic")
        lines = []
        for line in record["diagnostics"]:
            s = line.split()
            if s[0] in ("ACCEPTED", "RESUPPLY"):
                continue
            if s[0] == "BACKUP" and int(s[2]) in original:
                s[3:] = map(str, original[int(s[2])])
            if s[0] == "ROUTE":
                t = int(s[2])
                s[-2] = str(int(s[-2]) - advances.get(t, 0))
                s[-1] = str(int(s[-1]) - output.get(t, 0))
            if s[0] == "COST":
                s[4] = str(int(s[4]) - len(advances))
                repeated = sum(output.get(t, 0) for t in moves)
                s[5] = str(int(s[5]) - sum(advances.values()) - sum(output.values()) - repeated)
            lines.append(" ".join(s))
        record["diagnostics"] = lines
    return old
