"""ID-defined FoF counterparts and aperture quantities on ordered snapshots."""
from collections import Counter
import math
from statistics import median


def require(ok, message):
    if not ok:
        raise ValueError(message)


class Partition:
    """The row numbers are shared across catalogues. Leaders need not be."""

    def __init__(self, ids, labels):
        require(len(ids) == len(labels) > 0 and ids[0] >= 0
                and all(a < b for a, b in zip(ids, ids[1:])), "expected ordered IDs")
        self.ids = ids
        owners, self.index, self.members = {}, [], {}
        for i, label in enumerate(labels):
            leader = owners.setdefault(label, ids[i])
            self.index.append(leader)
            self.members.setdefault(leader, []).append(i)

    def choose(self, rows):
        counts = Counter(self.index[i] for i in rows)
        shared = max(counts.values())
        best = [leader for leader, n in counts.items() if n == shared]
        return min(best), shared, len(best)

    def match(self, leader, target):
        require(self.ids == target.ids, "mismatched particle IDs")
        anchor = self.members[leader]
        chosen, shared, ties = target.choose(anchor)
        rows = target.members[chosen]
        reverse, _, reverse_ties = self.choose(rows)
        return dict(leader=chosen, size=len(rows), shared=shared, ties=ties,
                    reverse=reverse, reverse_ties=reverse_ties,
                    reciprocal=reverse == leader, jaccard=shared/(len(anchor)+len(rows)-shared))


def centre(points, box):
    """Unwrap about the first ID before finding each axis median."""
    coords = list(zip(*points, strict=True))
    require(len(coords) == 3 and box > 0 and all(0 <= x < box for axis in coords for x in axis),
            "invalid periodic positions")
    centre, width = [], []
    for axis in coords:
        start = axis[0]
        offsets = [x-start - box*math.floor((x-start)/box+0.5) for x in axis]
        centre.append((start + median(offsets)) % box)
        width.append(max(offsets)-min(offsets))
    return centre, max(width)


def balance(coarse, local, before, after):
    """Count gained IDs in the local sphere and lost IDs in the coarse sphere."""
    left, right = set(coarse), set(local)
    gained, lost = right-left, left-right
    require(len(right)-len(left) == len(gained)-len(lost), "unbalanced changes")
    return dict(gained=len(gained), gained_inside=len(gained & set(after)),
                lost=len(lost), lost_inside=len(lost & set(before)))
