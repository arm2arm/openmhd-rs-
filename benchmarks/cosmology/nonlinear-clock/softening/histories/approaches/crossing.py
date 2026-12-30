"""One REANA replay and an independent search using buckets of one softening."""
from collections import defaultdict
import contextlib
import csv
import gzip
import io
import itertools
import json
from math import floor, remainder
import os
from pathlib import Path

from case import read_trace, run, SMALL
from packet import compact, digest, require, restore, SIZE

EPS = .02
SIDE = 5000
DIV = dict(refresh=1, inward=1, outward=1, finer=16, finest=64)


def separation2(u, v):
    return sum(remainder(a-b, 100.)**2 for a, b in zip(u, v))


def positions(path):
    with path.open() as f:
        next(f)
        rows = [tuple(map(float, s.split(",")[2:5])) for s in f]
    require(len(rows) == SIZE, "particle count")
    return rows


def inventory(data):
    raw = bytes.fromhex(data["bins"])
    require(len(raw) == SIZE*5 and max(raw) <= 12, "invalid schedule")
    return [raw[s:s+SIZE] for s in range(0, len(raw), SIZE)]


def independent(before, middle, old, new):
    # A slowing pair must have a previously fastest endpoint assigned
    # a lower bin. Index only these points and scan every other particle.
    changes = [i for i in range(SIZE) if new[i] < old[i]]
    pairs = {}
    for pts in (before, middle):
        boxes = defaultdict(list)
        for i in changes:
            index = [floor(x/EPS) for x in pts[i]]
            for d in itertools.product((-1, 0, 1), repeat=3):
                boxes[tuple((x+k) % SIDE for x, k in zip(index, d))].append(i)
        for j, p in enumerate(pts):
            for i in boxes.get(tuple(floor(x/EPS) % SIDE for x in p), ()):
                if i == j or max(new[i], new[j]) >= max(old[i], old[j]):
                    continue
                a = separation2(before[i], before[j])
                b = separation2(middle[i], middle[j])
                if (a < EPS**2) != (b < EPS**2):
                    pairs[min(i,j), max(i,j)] = (a,b)
    return pairs


def validate(plan, data):
    tag = plan["key"].split("-")[1]
    require(float(plan["command"][6]) == .00125/DIV[tag], "eta")
    series = read_trace(data, plan)
    old, new, inward, outward, used = inventory(data)
    expected = {"inward": bytearray(new), "outward": bytearray(new)}
    found = {}
    for row in csv.DictReader(data["crossings"].splitlines()):
        i, j = int(row["id1"])-1, int(row["id2"])-1
        a, b = float(row["r0sq"]), float(row["r1sq"])
        require(0 <= i < j < SIZE and (i,j) not in found
                and (a < EPS**2) != (b < EPS**2), "invalid crossing")
        found[i,j] = (a,b)
        slow = max(old[i], old[j])
        require(max(new[i], new[j]) < slow, "no pair slowdown")
        dest = expected["inward" if b < EPS**2 else "outward"]
        for k in (i, j):
            if old[k] == slow:
                dest[k] = old[k]
    require(inward == expected["inward"] and outward == expected["outward"]
            and used == expected.get(tag, new), "incorrect mask")
    clock = list(csv.DictReader(data["block_timesteps.csv"].splitlines()))
    for step, bins in enumerate((old, used), 1):
        block = [int(r["particles"]) for r in clock if int(r["step"]) == step]
        require(block == [bins.count(b) for b in range(max(bins)+1)], "bin populations")
    # None of the 19 sparse historical IDs proposes any slowdown on the two base inputs.
    for i, (first, second) in series.items():
        require(first["bin"] == old[i-1] and second["bin"] == new[i-1] == used[i-1],
                "trace bin and full schedule disagree")
    return series, found


def execute(plan):
    key = plan["key"]
    os.environ["C1_MIDPOINT"] = key.split("-")[1]
    with contextlib.redirect_stdout(io.StringIO()) as out:
        run(plan)
    report = json.loads(out.getvalue())
    archive = Path("trace.json.gz")
    data = json.loads(gzip.decompress(archive.read_bytes()))
    require(set(data) == set(SMALL), "trace inventory")
    for name, value in plan["sparse"].items():
        require(digest(data[name].encode()) == value, "original trace " + name)
    data["bins"] = Path("bins.bin").read_bytes().hex()
    data["crossings"] = Path("crossings.csv").read_text()
    states, found = validate(plan, data)
    old, new, *_ = inventory(data)
    path = Path("native/particles-0009.csv")
    middle = positions(path)
    require(all(middle[i-1] == tuple(s[0]["x1"]) for i, s in states.items()), "midpoint state")
    direct = independent(positions(Path("initial.csv")), middle, old, new)
    require(found.keys() == direct.keys() and all(abs(a-b) < 1.e-16 for k in found
            for a,b in zip(found[k], direct[k])), "independent crossing inventory")
    data["points"] = {str(i+1): middle[i] for pair in found for i in pair}
    report["midpoint"] = digest(path.read_bytes())
    if plan.get("middle"):
        require(plan["middle"] == report["midpoint"], "previous midpoint snapshot")
    report["candidates"] = len(found)
    end = compact(Path("native/particles-0001.csv").read_bytes())
    require(digest(restore(end, plan["end"])) == report["files"]["particles-0001.csv"],
            "binary endpoint round trip")
    Path("end.bin").write_bytes(end)
    report["end_packet"] = digest(end)
    packet = gzip.compress(json.dumps(data, sort_keys=True).encode(), compresslevel=6, mtime=0)
    archive.write_bytes(packet)
    report["trace"] = digest(packet)
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    execute(json.loads(Path("plan.json").read_bytes()))
