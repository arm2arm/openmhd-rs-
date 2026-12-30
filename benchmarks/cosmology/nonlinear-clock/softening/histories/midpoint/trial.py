"""One fixed-PM replay on REANA with a checked inventory of changed pair clocks."""
import contextlib
import csv
import gzip
import io
import json
import math
import os
from pathlib import Path

from case import read_trace, run, SMALL
from packet import SIZE, digest, require

TARGET = 246757
BASE = ("refresh", "hold", "only", "except")
DIVISORS = {**dict.fromkeys(BASE, 1), "joint": 4, "finer": 16, "finest": 64}


def validate(plan, data):
    key = plan["key"]
    records = read_trace(data, plan)
    packed = bytes.fromhex(data["bins"])
    require(len(packed) == SIZE * 3 and max(packed) <= 12, "invalid schedule")
    old, new, used = (packed[i:i+SIZE] for i in range(0, len(packed), SIZE))
    clock = list(csv.DictReader(data["block_timesteps.csv"].splitlines()))
    for n, bins in enumerate((old, used), 1):
        block = [int(r["particles"]) for r in clock if int(r["step"]) == n]
        require(block == [bins.count(b) for b in range(max(bins)+1)], "bin populations")
    for i, series in records.items():
        opening, closing = series
        # The 19 registered base IDs all retain their proposed bin. No change
        # to their opening rule or to the earlier sparse checker is needed.
        require(opening["bin"] == old[i-1] and closing["bin"] == new[i-1] == used[i-1],
                "trace bin and full schedule disagree")
    if key in BASE:
        require(old[TARGET-1] == new[TARGET-1] == 2, "target changes bin")
        for r in records[TARGET]:
            require(abs(math.log(r["end"]/r["start"])/4 - .0003125) < 1.e-15, "target width")
    rows = list(csv.DictReader(data["neighbours"].splitlines()))
    order = []
    for r in rows:
        i = int(r["id"])
        require(0 < i <= SIZE and i != TARGET
                and [int(r[k]) for k in ("old", "new", "used")] == [b[i-1] for b in (old, new, used)]
                and max(old[i-1], old[TARGET-1]) != max(new[i-1], new[TARGET-1]), "changed pair")
        force = math.hypot(*(float(r["g"+k]) for k in "xyz"))
        require(math.isfinite(force), "nonfinite short force")
        order.append((-force, i))
    require(order == sorted(order) and len({i for _, i in order}) == len(order), "pair ranking")
    focus = order[0][1] if order else None
    if key in ("only", "except"):
        require(focus is not None, "no single-ID intervention")
    expected = bytearray(old if key in ("only", "hold") else new)
    if key == "only":
        expected[focus-1] = new[focus-1]
    if key == "except":
        expected[focus-1] = old[focus-1]
    require(used == expected, "intervention mask")
    return records, rows, (old, new, used)


def check_midpoint(records, rows, bins):
    """Scan all positions independently of the solver's spatial buckets."""
    from adaptive_run import snapshot
    epoch = records[TARGET][0]["end"]
    file = Path("native/particles-0009.csv")
    with file.open() as stream:
        (roster, mass), _, _ = snapshot(stream, epoch)
    require(roster == list(range(1, SIZE+1)), "ordered midpoint IDs")
    with Path("initial.csv").open() as stream:
        require(mass == float(next(csv.DictReader(stream))["mass"]), "midpoint mass")
    old, new, _ = bins
    origin = records[TARGET][0]["x1"]
    found = {int(r["id"]): r for r in rows}
    with file.open() as stream:
        next(stream)
        for i, line in enumerate(stream, 1):
            if i in records:
                fields = line.split(",")
                require(list(map(float, fields[2:5])) == records[i][0]["x1"]
                        and list(map(float, fields[8:])) == records[i][0]["q1"], "midpoint state")
            if i == TARGET or max(old[i-1], old[TARGET-1]) == max(new[i-1], new[TARGET-1]):
                continue
            x = map(float, line.split(",")[2:5])
            d = [math.remainder(v-y, 100.) for v, y in zip(x, origin)]
            if math.hypot(*d) >= 8 * 1.5 * 100. / 512:
                continue
            item = found.pop(i)
            require(d == [float(item["d"+axis]) for axis in "xyz"], "midpoint separation")
    require(not found, "spurious changed pair")
    return digest(file.read_bytes())


def execute(plan):
    key = plan["key"]
    require(float(plan["command"][6]) == .00125/DIVISORS[key], "eta")
    os.environ["C1_MIDPOINT"] = key
    with contextlib.redirect_stdout(io.StringIO()) as out:
        run(plan)
    report = json.loads(out.getvalue())
    archive = Path("trace.json.gz")
    data = json.loads(gzip.decompress(archive.read_bytes()))
    require(set(data) == set(SMALL), "trace inventory")
    for name, value in plan["sparse"].items():
        require(digest(data[name].encode()) == value, "original trace " + name)
    data["bins"] = Path("bins.bin").read_bytes().hex()
    data["neighbours"] = Path("neighbours.csv").read_text()
    records, rows, bins = validate(plan, data)
    report["midpoint"] = check_midpoint(records, rows, bins)
    report["focus"] = int(rows[0]["id"]) if rows else None
    report["candidates"] = len(rows)
    report["ordinary_trace"] = report["trace"]
    packet = gzip.compress(json.dumps(data, sort_keys=True).encode(), compresslevel=6, mtime=0)
    archive.write_bytes(packet)
    report["trace"] = digest(packet)
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    execute(json.loads(Path("plan.json").read_bytes()))
