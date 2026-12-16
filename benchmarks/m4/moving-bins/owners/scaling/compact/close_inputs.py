"""Audit separate vector and cleaning stencils across mixed Lloyd synchronizations."""
from compact_run import require
from compare_checkpoints import histories
from plane_rows import without_timing
from stencil_open import cost, entries


def work(lines):
    return int(next(line.split()[-2] for line in lines if line.startswith("COST ")))


def audit(before, after):
    """Match the two histories and reconcile transfers against the preceding exchange."""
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
    opens = [5, 9, 13]
    stages = sorted(closes+opens)
    counts = {t: [] for t in stages}
    # The control closes with one framed sealed block per producer.
    # Reopening formerly carried ordinal and tick with every A, phi pair.
    frame = (8+17+64+24)*(ranks-1)
    tags = ("INPUTS", "AVECTOR", "CLEANING")
    for i, (prior, trial) in enumerate(zip(left["ranks"], right["ranks"], strict=True)):
        require(prior["trace"] == trial["trace"], "rank history")
        a, b = prior["diagnostics"], trial["diagnostics"]
        for tag in tags:
            entries(a, tag, i, [])
        accepted = entries(b, "ACCEPTED", i, closes)
        gas = entries(b, "CLOSEGAS", i, closes)
        opened = entries(b, "OPENROWS", i, opens)
        inputs, vectors, scalars = (entries(b, tag, i, stages) for tag in tags)
        routes0, routes1 = (entries(lines, "ROUTE", i, ticks) for lines in (a, b))
        total_bytes, total_work = 0, 0
        for t in ticks:
            x, y = routes0[t], routes1[t]
            require(len(x) == len(y) == 8 and min(x+y) >= 0 and
                    x[:-2] == y[:-2] and x[-1] == y[-1], "route or output changed")
            delta = 0
            if t in inputs:
                size, own, shadow, vector, scalar, slopes, donors = inputs[t]
                require(size == n and 0 <= own <= shadow <= scalar <= vector <= n and
                        own <= donors <= slopes <= vector, "stencil sizes")
                for channel, size, label in ((vectors, vector, "vector"), (scalars, scalar, "scalar")):
                    require(channel[t][:-1] == [n, own, own, size-own], label+" delivery")
                    require(0 <= channel[t][-1] <= own*(ranks-1), label+" fanout")
                incoming = 24*(vector-own) + 8*(scalar-own)
                if t in closes:
                    require(accepted[t] == [n, own, 120+176*own] and
                            gas[t][:3] == [n, own, shadow] and gas[t][-1] == own, "closing ownership")
                    delta = incoming - (32*(n-own) + frame)
                    total_work += 2*own-1
                else:
                    require(opened[t][:4] == [n, own, shadow, vector], "opening inventory")
                    require(all(s[t] == s[t-1] for s in (inputs, vectors, scalars)), "reopening cut")
                    delta = incoming - 48*(vector-own)
                    total_work += own
                counts[t].append((own, shadow, vector, scalar, slopes, donors,
                                  vectors[t][-1], scalars[t][-1]))
            require(y[-2]-x[-2] == delta, "step receive delta")
            total_bytes += delta
        require(cost(b, i)-cost(a, i) == total_bytes, "total receive delta")
        require(work(b)-work(a) == total_work, "work count")
        # Strip only the records and counters independently checked above.
        for record in (prior, trial):
            kept = []
            for line in record["diagnostics"]:
                parts = line.split()
                if parts[0] in tags:
                    continue
                if parts[0] == "COST":
                    parts[-2:] = ["checked", "checked"]
                if parts[0] == "ROUTE":
                    parts[-2] = "checked"
                kept.append(" ".join(parts))
            record["diagnostics"] = kept
    totals = {}
    for tick, rows in counts.items():
        own, gas, vector, scalar, slopes, donors, sent_a, sent_phi = map(sum, zip(*rows, strict=True))
        require(own == n, "owner coverage")
        require(sent_a == vector-own and sent_phi == scalar-own, "unbalanced input transfers")
        totals[tick] = (gas, vector, scalar, slopes, donors)
    histories(left, right)
    return totals
