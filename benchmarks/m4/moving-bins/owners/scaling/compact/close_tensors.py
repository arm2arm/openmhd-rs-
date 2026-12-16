"""Audit end-of-window face tensor delivery using the preceding drift as a control."""
from compare_checkpoints import histories, require
from flux_moments import check_counts
from plane_rows import without_timing
from stencil_open import cost, entries


def audit(before, after):
    """Reconstruct the prior wire counts, then compare all remaining readouts."""
    left, right = without_timing(before), without_timing(after)
    case = left["case"]
    require(case["mode"] == "prior" and right["case"] == dict(case, mode="trial"),
            "case pair")
    right["case"] = case
    size = case["ranks"]
    require(size == len(left["ranks"]) == len(right["ranks"]), "rank count")
    require(left["checkpoint"] == right["checkpoint"], "checkpoint digest")
    ticks = range(1, 17)
    closes = [4, 8, 12, 16]
    interior = [t for t in ticks if t not in closes]
    groups = {t: [] for t in closes}
    for i, (prior, trial) in enumerate(zip(left["ranks"], right["ranks"], strict=True)):
        require(prior["trace"] == trial["trace"], "rank history")
        a, b = prior["diagnostics"], trial["diagnostics"]
        stock = entries(b, "TENSORS", i, ticks)
        drift = entries(a, "TENSORS", i, interior)
        for t in interior:
            require(stock[t] == drift[t], "interior delivery changed")
        base, reduced = (entries(log, "PAIRING", i, ticks) for log in (a, b))
        first, second = (entries(log, "ROUTE", i, ticks) for log in (a, b))
        planes = entries(b, "PLANES", i, ticks)
        polygons = entries(b, "POLYGONS", i, ticks)
        curl = entries(b, "CLOSECURL", i, closes)
        saved = {}
        for t in ticks:
            x, y = first[t], second[t]
            require(len(x) == len(y) == 8 and min(x+y) >= 0 and
                    x[:-2] == y[:-2] and x[-1] == y[-1], "route or checkpoint")
            delta = 0
            if t in closes:
                p, q = base[t], reduced[t]
                require(len(p) == len(q) == 11 and min(p+q) >= 0 and
                        p[:6]+p[8:] == q[:6]+q[8:], "clipping or ownership")
                owned, local, _, _, _, produced, emitted, received, *_ = q
                total, here, remote = planes[t]
                require(here == produced <= local <= total == here+remote and
                        polygons[t][:2] == [local, total] and
                        curl[t][:2] == [case["side"]**3, owned], "face coverage")
                # On these meshes the symmetric six-word representation
                # is exact, with a one-byte flag per face. The general
                # encoder also supports nine words for asymmetric inputs.
                require(p[6]-emitted == 49*here and p[7]-received == 49*remote,
                        "tensor publication bytes")
                # Fixed contacts and unchanged cuts within a window imply
                # identical tensor subscriptions for the last two drifts.
                require(stock[t] == drift[t-1], "previous drift tensor inventory")
                groups[t].append((stock[t], polygons[t], q))
                delta = 49*remote - stock[t][3]
                saved[t] = delta
            require(x[-2] - y[-2] == delta, "step receive delta")
        # No synchronization occurs in the two intentionally retried ticks.
        require(cost(a, i)-cost(b, i) == sum(saved.values()), "total receive delta")
        cleaned = []
        for line in b:
            row = line.split()
            if row[0] == "COST":
                row[-1] = str(int(row[-1]) + sum(saved.values()))
            elif row[0] in ("TENSORS", "PAIRING", "ROUTE") and int(row[2]) in closes:
                t = int(row[2])
                if row[0] == "TENSORS":
                    continue
                if row[0] == "PAIRING":
                    row[9:11] = map(str, base[t][6:8])
                else:
                    row[-2] = str(int(row[-2])+saved[t])
            cleaned.append(" ".join(row))
        trial["diagnostics"] = cleaned
    histories(left, right)
    result = {}
    for t, group in groups.items():
        tensors, polygons, pairing = zip(*group, strict=True)
        check_counts(tensors, polygons, size)
        owned, incident, _, _, _, faces, outgoing, incoming, *_ = map(sum, zip(*pairing, strict=True))
        require(owned == case["side"]**3 and all(p[1] == faces for p in polygons),
                "global face catalogue")
        require(all(p[6]+p[7] == outgoing for p in pairing), "published records")
        resident, sent, got, charge = map(sum, zip(*tensors, strict=True))
        require(resident == incident+got < faces*size and sent == got > 0,
                "third-party tensor deliveries")
        result[t] = (faces*size, incident, resident, got, incoming, charge)
    return result
