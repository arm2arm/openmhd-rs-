"""Reconstruct the former per-cell wire totals from an owner-block run."""
from compare_checkpoints import histories, require
from plane_rows import without_timing
from stencil_open import cost, entries


def recover(doc):
    """Check every participant before restoring only the old protocol's charges."""
    data = without_timing(doc)
    spec = data["case"]
    ranks = spec["ranks"]
    cells = spec["side"] ** 3
    count = {"prefix": 2, "restart": 14}.get(spec["mode"], 16)
    ticks = range(1, count + 1)
    # The migration controls reject the first two advances before logging
    # their replay. COST includes those original advances. ROUTE does not.
    retry = spec["mode"] == "trial" and cells == 64 and ranks in (3, 8)
    require(spec["mode"] in ("trial", "restart", "prefix") and
            len(data["ranks"]) == ranks > 1 and cells in (64, 512), "block case")
    totals = {t: [0, 0, 0, 0] for t in ticks}
    for i, record in enumerate(data["ranks"]):
        log = record["diagnostics"]
        cost(log, i)
        require(sum(s.startswith("RESTORED ") for s in log) == int(retry), "retry")
        blocks = entries(log, "BLOCKS", i, ticks)
        pairs = entries(log, "PAIRING", i, ticks)
        planes = entries(log, "PLANES", i, ticks)
        routes = entries(log, "ROUTE", i, ticks)
        entries(log, "TENSORS", i, ticks)
        work = traffic = 0
        delta = {}
        for t in ticks:
            # One tile, every rank active, unit cube and bit-symmetric
            # tensors. Non-unit domains exercise the distance escape in Rust.
            require(blocks[t] == [1, ranks - 1, 0, 0], "block count or distance")
            require(len(pairs[t]) == 11 and min(pairs[t]) >= 0, "clipping row")
            owned, incident, _, _, _, faces, sent, got, *_ = pairs[t]
            total, local, remote = planes[t]
            require(0 < owned < cells and faces == local <= incident <= total and
                    total == local + remote, "face inventory")
            require(sent == 192 + 97 * owned + 41 * local and
                    got == 192 * (ranks - 1) + 97 * (cells - owned) + 41 * remote,
                    "block publication")
            old_sent = 273 * owned + 56 * local
            old_got = 273 * (cells - owned) + 56 * remote
            # The MPI packet envelope adds one index, a success bit in
            # one byte and a length. The per-rank length word cancels.
            saving = old_got - got + 17 * (cells - owned - (ranks - 1))
            require(saving > 0 and len(routes[t]) == 8 and
                    min(routes[t]) >= 0 and routes[t][-2] >= got, "route")
            delta[t] = (old_sent, old_got, saving)
            repeats = 2 if retry and t <= 2 else 1
            work += repeats * (owned - 1)
            traffic += repeats * saving
            for j, v in enumerate([owned, local, total, saving]):
                totals[t][j] += v
        clean = []
        for line in log:
            row = line.split()
            if row[0] == "BLOCKS":
                continue
            if row[0] == "PAIRING":
                row[9:11] = map(str, delta[int(row[2])][:2])
            elif row[0] == "ROUTE":
                row[-2] = str(int(row[-2]) + delta[int(row[2])][2])
            elif row[0] == "COST":
                row[-2] = str(int(row[-2]) + work)
                row[-1] = str(int(row[-1]) + traffic)
            clean.append(" ".join(row))
        record["diagnostics"] = clean
    for owned, faces, replicas, _ in totals.values():
        require(owned == cells and faces * ranks == replicas, "global drift coverage")
    return data


def audit(before, after):
    """Compare two routes in the same executable, including pending digests."""
    left, right = without_timing(before), recover(after)
    require(left["case"]["mode"] == "prior" and
            right["case"] == dict(left["case"], mode="trial"), "case pair")
    require(left["checkpoint"] == right["checkpoint"], "final checkpoint")
    right["case"] = left["case"]
    for i, (a, b) in enumerate(zip(left["ranks"], right["ranks"], strict=True)):
        require(a["trace"] == b["trace"], "rank history or intermediate checkpoint")
        require(cost(a["diagnostics"], i) == cost(b["diagnostics"], i), "receive total")
    histories(left, right)
