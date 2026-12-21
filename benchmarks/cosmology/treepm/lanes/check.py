"""Check the ordered short fields and the independent mixed-clock restart."""
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics
import struct


def require(condition, label):
    if not condition:
        raise ValueError(label)


def fields(name, workers, lanes):
    path = Path(name)
    data = (path / "short.bin").read_bytes()
    nodes, exact, groups, covered, energy = struct.unpack_from("<4Qd", data)
    counts = [nodes, exact, groups, covered]
    lines = (path / "timing").read_text().splitlines()
    require(lines[0].split() == ["COUNTS", *map(str, [workers, lanes, *counts])], "team or census")
    cluster = name.startswith("group-")
    truth = "truth-clusters" if cluster else "truth-lattice"
    independent = int(Path(truth, "pairs").read_text())
    require(nodes > 0 and exact > 0 and covered == independent, "direct pair inventory")
    if cluster:
        require(groups > 0 and covered > exact, "missing quadrupole")
    else:
        require(groups == 0 and covered == exact, "unexpected lattice grouping")
    seconds = [float(line.split()[1]) for line in lines[1:] if line.startswith("SECONDS ")]
    require(len(seconds) == 3 and all(0 < t < math.inf for t in seconds), "timestamps")
    rows = list(struct.iter_unpack("<5d", data[40:]))
    require(len(rows) == 32**3 and all(math.isfinite(x) for r in rows for x in r), "fields")
    require(math.fsum(r[0] for r in rows) == 1, "mass")
    net = math.hypot(*(math.fsum(r[0]*r[k] for r in rows) for k in (1, 2, 3)))
    integral = 0.5*math.fsum(r[0]*r[4] for r in rows)
    require(net < 1e-12 and abs(energy-integral) < 1e-10*(1+abs(integral)), "reciprocity")
    return rows, dict(workers=workers, lanes=lanes, counts=counts, energy=energy,
                      potential_integral=integral, momentum_residual=net, direct_pairs=independent,
                      seconds=seconds, median=statistics.median(seconds),
                      peak_kib=int((path / "rss").read_text()), sha256=hashlib.sha256(data).hexdigest())


def read(path):
    with path.open() as stream:
        return list(csv.reader(stream))[1:]


def snapshots():
    live = {k: Path(k, "live") for k in ("plain", "single", "team", "restart")}
    for k in live:
        config = (live[k] / "configuration.txt").read_text().splitlines()
        require(("tree_lanes=144" in config) == (k != "plain"), "lane provenance")
    for name in ("snapshots.csv", "block_timesteps.csv"):
        require(len({(live[k]/name).read_bytes() for k in ("plain", "single", "team")}) == 1,
                "changed clocks or epochs")
    bins = read(live["team"] / "block_timesteps.csv")
    require({r[0] for r in bins} == {"1", "2"} and len({r[3] for r in bins if int(r[4])}) > 1,
            "mixed clocks")
    for step in ("1", "2"):
        require(sum(int(r[4]) for r in bins if r[0] == step) == 16**3, "particle ownership")
    require([r[1:-1] for r in bins if r[0] == "2"] ==
            [r[1:-1] for r in read(live["restart"] / "block_timesteps.csv")], "resumed clocks")
    maximum = 0.
    for i in range(3):
        file = f"particles-{i:04}.csv"
        reference = read(live["plain"] / file)
        current = read(live["team"] / file)
        require(len(current) == len(reference) == 16**3, "snapshot extent")
        data = (live["team"]/file).read_bytes()
        require(data == (live["single"]/file).read_bytes(), "changed worker count")
        if i:
            require(data == (live["restart"]/f"particles-{i-1:04}.csv").read_bytes(), "restart")
        for a, b in zip(reference, current):
            require(a[:2] == b[:2] and len(a) == len(b) == 11, "identity or mass")
            for x, y in zip(a[2:], b[2:]):
                error = abs(float(x)-float(y))
                require(error < 1e-11, "serial state")
                maximum = max(maximum, error)
    require((live["team"]/"particles-0000.csv").read_bytes() !=
            (live["team"]/"particles-0002.csv").read_bytes(), "stationary output")
    return dict(max_state_difference=maximum, bins=bins)


def compare(prefix):
    a, plain = fields(prefix+"serial", 1, 0)
    _, single = fields(prefix+"ordered", 1, 144)
    b, team = fields(prefix+"parallel", 10, 144)
    require(plain["counts"] == single["counts"] == team["counts"], "changed coverage")
    require(single["sha256"] == team["sha256"], "nondeterministic field")
    require(all(p[0] == q[0] for p, q in zip(a, b)), "mass order")
    errors = [max(abs(p[k]-q[k]) for p, q in zip(a, b)) for k in range(1, 5)]
    energy_error = abs(plain["energy"]-team["energy"])
    require(max(errors) < 1e-11 and energy_error < 1e-10, "serial force, potential or energy")
    return dict(serial=plain, ordered=single, parallel=team,
                max_field_difference=errors, energy_difference=energy_error,
                speed_ratio=plain["median"]/team["median"])


def main():
    print(json.dumps(dict(lattice=compare(""), clusters=compare("group-"), **snapshots()),
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
