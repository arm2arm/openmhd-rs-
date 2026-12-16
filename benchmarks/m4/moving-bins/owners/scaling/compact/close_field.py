"""Audit owner-held magnetic field rows across mixed Lloyd synchronizations."""
from compact_run import require
from compare_checkpoints import histories
from plane_rows import without_timing
from stencil_open import cost, entries


def work(lines):
    return int(next(line.split()[-2] for line in lines if line.startswith("COST ")))


def audit(before, after):
    """Match the two histories and reconcile every charged magnetic transfer."""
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
    counts = {t: [] for t in closes}
    transfers = {t: [] for t in stages}
    # One framed producer hash per peer at every close. Payloads contain
    # three doubles per incoming row, both at close and at reopening.
    digest_bytes = (8+17+32)*(ranks-1)
    for i, (prior, trial) in enumerate(zip(left["ranks"], right["ranks"], strict=True)):
        require(prior["trace"] == trial["trace"], "rank history")
        a, b = prior["diagnostics"], trial["diagnostics"]
        entries(a, "CLOSEFIELD", i, [])
        entries(a, "FIELDCUT", i, [])
        accepted = entries(b, "ACCEPTED", i, closes)
        gas = entries(b, "CLOSEGAS", i, closes)
        opened = entries(b, "OPENROWS", i, opens)
        field = entries(b, "CLOSEFIELD", i, closes)
        cuts = entries(b, "FIELDCUT", i, stages)
        for t in closes:
            size, own, temporary, witness, kept = field[t]
            total, owners, stencil, review, union, records = gas[t]
            require(size == total == n and own == owners == records and
                    accepted[t] == [n, own, 120+176*own], "closing ownership")
            require(0 <= own <= stencil <= union <= n and review <= union <= stencil+review,
                    "gas subscriptions")
            require(temporary == (n if i == 0 else union) and
                    witness == (n if i == 0 else own) and kept == own, "field storage")
            counts[t].append((own, temporary, witness, kept))
            require(cuts[t][:4] == [n, own, own, temporary-own], "closing delivery")
            if t+1 in opened:
                require(opened[t+1][:3] == [n, own, stencil] and
                        cuts[t+1][:4] == [n, own, own, stencil-own], "opening delivery")

        routes0, routes1 = (entries(lines, "ROUTE", i, ticks) for lines in (a, b))
        total_bytes, total_work = 0, 0
        for t in ticks:
            x, y = routes0[t], routes1[t]
            require(len(x) == len(y) == 8 and min(x+y) >= 0 and
                    x[:-2] == y[:-2] and x[-1] == y[-1], "route or output changed")
            extra = 0
            if t in cuts:
                _, produced, _, incoming, outgoing = cuts[t]
                require(0 <= outgoing <= produced*(ranks-1), "field fanout")
                transfers[t].append((incoming, outgoing))
                extra = 24*incoming + (digest_bytes if t in closes else 0)
                total_work += produced + int(t in closes)
            require(y[-2]-x[-2] == extra, "step receive delta")
            total_bytes += extra
        require(cost(b, i)-cost(a, i) == total_bytes, "total receive delta")
        require(work(b)-work(a) == total_work, "work count")
        # Only the two new records and independently verified counters differ.
        for record in (prior, trial):
            kept = []
            for line in record["diagnostics"]:
                parts = line.split()
                if parts[0] in ("CLOSEFIELD", "FIELDCUT"):
                    continue
                if parts[0] == "COST":
                    parts[-2:] = ["checked", "checked"]
                if parts[0] == "ROUTE":
                    parts[-2] = "checked"
                kept.append(" ".join(parts))
            record["diagnostics"] = kept
    for slices in counts.values():
        own, _, _, kept = zip(*slices, strict=True)
        require(sum(own) == sum(kept) == n, "global field coverage")
    for rows in transfers.values():
        received, sent = zip(*rows, strict=True)
        require(sum(received) == sum(sent), "unbalanced magnetic transfers")
    histories(left, right)
    return counts
