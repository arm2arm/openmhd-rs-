"""Directional FoF ledger and independent standard-library replay for #66."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations, product
import json
import math
from pathlib import Path
import struct
import sys

sys.path.append(str(Path(__file__).resolve().parent / "../../.."))
from adaptive_overlap import overlap, require

N = 64**3
BOX = 100.
LINK = 0.2 * BOX / N**(1/3)
EDGES = [64, 128, 256, 512, 1024, 2048, 4096, N+1]
CLOCKS = ("coarse", "fine", "local", "joint")
RECORD = struct.Struct("<Qddd")


def independent(points):
    """Periodic cell list. Each new particle joins every earlier neighbour."""
    side = math.floor(BOX / LINK)
    cells = defaultdict(list)
    parent = list(range(len(points)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, point in enumerate(points):
        require(len(point) == 3 and all(0 <= x < BOX for x in point), "invalid position")
        cell = tuple(int(x*side/BOX) for x in point)
        for key in product(*[((k-1) % side, k, (k+1) % side) for k in cell]):
            for j in cells.get(key, ()):
                d2 = 0.
                for x, y in zip(point, points[j]):
                    d = abs(x-y)
                    d = min(d, BOX-d)
                    d2 += d*d
                if d2 <= LINK*LINK:
                    a, b = root(i), root(j)
                    parent[max(a, b)] = min(a, b)
        cells[cell].append(i)
    return [root(i) for i in range(len(points))]


def octant(points):
    """Take a mean unwrapped relative to the first (leader) particle."""
    index = 0
    for axis, x in enumerate(points[0]):
        offsets = ((p[axis] - x + BOX/2) % BOX - BOX/2 for p in points)
        centre = (x + math.fsum(offsets)/len(points)) % BOX
        index |= int(centre >= BOX/2) << axis
    return index


def partition(ids, points, labels):
    require(len(ids) == len(points) == len(labels) and all(a < b for a, b in zip(ids, ids[1:])),
            "misaligned or unsorted inputs")
    sizes = Counter(labels)
    leaders = {}
    groups = defaultdict(list)
    digest = sha256()
    for i, p, k in zip(ids, points, labels):
        leader = leaders.setdefault(k, i)
        digest.update(struct.pack("<QQ", i, leader))
        if sizes[k] >= 64:
            groups[k].append(p)
    counts = {}
    for lo in (128, 256):
        regions = Counter(octant(val) for val in groups.values() if lo <= len(val) < 2*lo)
        counts[str(lo)] = [regions[i] for i in range(8)]
    return dict(partition_sha256=digest.hexdigest(), groups=len(sizes), octants=counts)


def bin_change(left, right, counts, lower):
    """Contributions to [lower,2*lower) counting jumps across both edges twice."""
    changes = {}
    for edge in (lower, 2*lower):
        changes[str(edge)] = dict(
            up=[g["leader"] for g in left if g["reciprocal"] and g["size"] < edge <= g["best_size"]],
            down=[g["leader"] for g in left if g["reciprocal"] and g["best_size"] < edge <= g["size"]])
    unpaired = [[g["leader"] for g in rows if not g["reciprocal"] and g["bin"] == str(lower)]
                for rows in (left, right)]
    low, high = (len(v["up"]) - len(v["down"]) for v in changes.values())
    diff = low - high + len(unpaired[1]) - len(unpaired[0])
    x, y = counts
    require(len(x) == len(y) == 8 and
            [sum(x), sum(y)] == [sum(g["bin"] == str(lower) for g in rows) for rows in (left, right)]
            and diff == sum(y)-sum(x), "incomplete signed bin ledger")
    d = [b-a for a, b in zip(x, y)]
    variance = (8/7)*sum((v-diff/8)**2 for v in d)
    return dict(change=diff, crossings=changes, unpaired=unpaired, octant_changes=d,
                spatial_se=math.sqrt(variance), sqrt_counts=[math.sqrt(sum(v)) for v in counts])


def audit(ids, a, b, pa, pb):
    result = overlap(ids, a, b, EDGES)
    left, right = (result[k]["groups"] for k in ("candidate", "reference"))
    bins = {str(lo): bin_change(left, right, [p["octants"][str(lo)] for p in (pa, pb)], lo)
            for lo in (128, 256)}
    # adaptive_overlap describes events from reference to candidate.
    return dict(left=left, right=right, splits=result["merger_leaders"],
                mergers=result["split_leaders"], bins=bins, membership=result["membership"])


def pin(row):
    return sha256(json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def replay(folder):
    """Four position extracts named by clock. Verify the common ID order."""
    labels, parts, inputs = {}, {}, {}
    ids = None
    for key in CLOCKS:
        raw = (folder/(key+".bin")).read_bytes()
        inputs[key] = sha256(raw).hexdigest()
        require(len(raw) == N*RECORD.size, "wrong catalogue length")
        rows = list(RECORD.iter_unpack(raw))
        current = [r[0] for r in rows]
        require(ids is None or ids == current, "different particle IDs")
        ids = current
        points = [r[1:] for r in rows]
        labels[key] = independent(points)
        parts[key] = partition(ids, points, labels[key])
    pairs = {}
    for a, b in combinations(CLOCKS, 2):
        result = audit(ids, labels[a], labels[b], parts[a], parts[b])
        pairs[a+"_"+b] = dict(bins=result["bins"], ledger_sha256=pin(result))
    return dict(inputs=inputs, partitions=parts, pairs=pairs)


if __name__ == "__main__":
    print(json.dumps(replay(Path(".")), sort_keys=True, allow_nan=False))
