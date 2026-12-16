"""Audit normal and chart-translation replay against the incident polygon build."""
from copy import deepcopy

from compact_run import require
from incident_clocks import census, events
from review_rows import verify

WORDS = 6
SAVED = 8 * WORDS


def recover(doc):
    """Undo only the measured protocol changes, retaining all other diagnostics."""
    old = deepcopy(doc)
    case = old["case"]
    ranks = case["ranks"]
    mode = case["mode"]
    require(len(old["ranks"]) == ranks, "rank inventory")
    active = mode not in ("control", "serial") and case["side"] == 4
    if not active:
        for i, record in enumerate(old["ranks"]):
            events(record, i, "PLANES", [])
        return old
    census(doc, True)
    count = {"restart": 14, "prefix": 2}.get(mode, 16)
    offset = 2 if mode == "restart" else 0
    ticks = range(1, count + 1)
    repeated = mode == "trial" and ranks in (3, 8)
    savings = [[0] * (count + 1) for _ in range(ranks)]
    work = [0] * ranks
    planes, pairs, reviews = [], [], []
    for i, record in enumerate(old["ranks"]):
        planes.append(events(record, i, "PLANES", ticks))
        pairs.append(events(record, i, "PAIRING", ticks))
        reviews.append(events(record, i, "REVIEWS", ticks))
    for t in ticks:
        rows = [r[t] for r in pairs]
        require(all(len(row) == 11 and min(row) >= 0 for row in rows), "paired inventory")
        owned = [p[0] for p in rows]
        imported = [p[2] for p in rows]
        check = [r[t] for r in reviews]
        before, after = verify(64, owned, imported, check)
        total = sum(p[5] for p in rows)
        published = sum(p[6] for p in rows)
        require(total > 0 and all(p[6] + p[7] == published for p in rows),
                "publication byte coverage")
        for i, row in enumerate(rows):
            require(planes[i][t] == [total, row[5], total - row[5]], "plane coverage")
            require(row[4] == 216 * 64 and row[8] == 0, "summary bytes or wide retry")
            savings[i][t] = SAVED * (total - row[5])
            if (t + offset) % 4 == 0:
                # The reference routed mixed summaries, but gathered full
                # summaries at a common clock. Only these clocks change.
                work[i] += owned[i] - check[i][0]
                savings[i][t] += before[i] - after[i]

    for i, record in enumerate(old["ranks"]):
        # The three- and eight-rank rollback trials deliberately repeat
        # their first two advances before the recorded trajectory starts.
        saved = sum(savings[i]) + (sum(savings[i][1:3]) if repeated else 0)
        restored = []
        for line in record["diagnostics"]:
            s = line.split()
            tag = s[0]
            if tag == "PLANES" or (tag == "REVIEWS" and (int(s[2]) + offset) % 4 == 0):
                continue
            if tag == "PAIRING":
                _, here, remote = planes[i][int(s[2])]
                s[9] = str(int(s[9]) + SAVED * here)
                s[10] = str(int(s[10]) + SAVED * remote)
            if tag == "ROUTE":
                s[-2] = str(int(s[-2]) + savings[i][int(s[2])])
            if tag == "COST":
                s[4] = str(int(s[4]) + work[i])
                s[5] = str(int(s[5]) + saved)
            restored.append(" ".join(s))
        record["diagnostics"] = restored
    return old


def without_timing(doc):
    """Validate sweep durations before comparing independent executions."""
    clean = deepcopy(doc)
    for record in clean["ranks"]:
        for i, line in enumerate(record["diagnostics"]):
            if line.startswith("SWEEPS "):
                words = line.split()
                require(len(words) == 7 and int(words[-1]) >= 0, "sweep duration")
                record["diagnostics"][i] = " ".join(words[:-1])
    return clean
