"""Check each mixed-tick moment cut and account for every routed byte."""
from copy import deepcopy

from compare_checkpoints import require
from flux_moments import check_counts
import incident_rows


def compare(left, right):
    before, _ = incident_rows.exposure(left, True)
    adjusted = deepcopy(right)
    size = right["case"]["ranks"]
    repeat = right["case"]["mode"] == "trial" and size in (3, 8)
    counts, coverage = {}, {}
    for rank, (old, new) in enumerate(zip(left["ranks"], adjusted["ranks"], strict=True)):
        def find(rows, tag):
            return [r.split() for r in rows["diagnostics"] if r.startswith(tag+" ")]
        base, trial = find(old, "PAIRING"), find(new, "PAIRING")
        polygons = find(new, "POLYGONS")
        require(polygons == find(old, "POLYGONS"), "altered polygon checks")
        tensors = find(new, "TENSORS")
        require(len(base) == len(trial) == len(tensors) == len(polygons), "tensor coverage")
        routed = saved = 0
        for a, b, p, row in zip(base, trial, polygons, tensors, strict=True):
            require(a[:9]+a[11:] == b[:9]+b[11:], "changed clipping or incidence")
            require(len(row) == 7 and row[1:3] == b[1:3] == p[1:3] and
                    int(row[1]) == rank, "tensor clock")
            tick = int(row[2])
            t = list(map(int, row[3:]))
            counts.setdefault(tick, []).append(t)
            coverage.setdefault(tick, []).append(list(map(int, p[3:])))
            # The removed face tensors used six or nine binary64 words
            # plus the symmetry flag. Count the rejected prefix too.
            faces = int(b[8])
            extra = int(a[9])-int(b[9])-49*faces
            require(0 <= extra <= 24*faces and extra % 24 == 0, "tensor payload")
            require(t[1] <= faces and t[0] <= int(p[4]), "tensor publisher")
            visits = 2 if repeat and tick <= 2 else 1
            routed += visits*t[3]
            saved += visits*(int(a[10])-int(b[10]))
        if tensors:
            require(0 < routed < saved, "tensor savings")
        new["diagnostics"] = [s for s in new["diagnostics"] if not s.startswith("TENSORS ")]
        lines = new["diagnostics"]
        cost, = find(new, "COST")
        require(int(cost[5]) >= routed, "tensor cost")
        i = lines.index(" ".join(cost))
        cost[5] = str(int(cost[5])-routed)
        lines[i] = " ".join(cost)
        if "received" in adjusted:
            adjusted["received"] -= routed
    for tick in counts:
        check_counts(counts[tick], coverage[tick], size)
    after, _ = incident_rows.exposure(adjusted, True)
    return before, after
