"""Replay the moment delivery and the previous polygon checks on one drift."""
import json
from pathlib import Path
import sys

import incident_vertices
from incident_vertices import require, sha


def check_counts(summary, polygons, size):
    require(len(summary) == size and all(len(r) == 4 and all(type(x) is int and x >= 0
            for x in r) for r in summary), "moment inventory")
    for (kept, sent, got, charge), (resident, total, _) in zip(summary, polygons, strict=True):
        require(kept == resident+got <= total and sent <= resident, "moment residency")
        # Each receive row has an ordinal and six or nine tensor entries.
        # The input seal and routing header cost 128 B per nonempty packet.
        # Senders receive a 32 B digest. Both exchanges also carry lengths.
        body = charge - 16*(size-1) - 57*got
        def blocks(rows):
            return range(int(rows > 0), min(rows, size-1)+1)
        def possible(remainder):
            return 0 <= remainder <= 24*got and remainder % 24 == 0
        require(any(possible(body - 32*a - 128*b)
                    for a in blocks(sent) for b in blocks(got)), "moment charge")
    sent = sum(r[1] for r in summary)
    require(sent == sum(r[2] for r in summary) <= polygons[0][1], "moment deliveries")


def verify(record):
    previous = incident_vertices.verify(record)
    size = record["shape"][2]
    items = record["tensors"]
    check_counts(items, record["polygons"], size)
    require(sum(v[1] for v in items) > 0, "missing third-party jobs")
    for row, counts, t in zip(record["ranks"], record["paired"], items, strict=True):
        require(t[0] < row[2] and t[1] <= counts[3], "excess moment storage")
        require(counts[5]+counts[1]+t[3] <= row[6], "missing traffic")
        require(row[0] > 0 or t[:3] == [0, 0, 0], "idle moment rank")
    return previous


def collect(folder, mode, n, size, workers, job, expected_nodes):
    rows, binding, nodes, paired = [], [], {}, []
    polygons, tensors = [], []
    for rank in range(size):
        stem = folder/f"rank-{rank}"
        log = stem.with_suffix(".log").read_text().splitlines()
        info, = [json.loads(v[8:]) for v in log if v.startswith("binding ")]
        binding.append([nodes.setdefault(info["node"], len(nodes)), info["cpus"]])
        lines = stem.with_suffix(".txt").read_text().splitlines()
        fields, = [v.split() for v in lines if v.startswith("DRIFT ")]
        require(fields[:5] == ["DRIFT", mode, str(n), str(workers), str(rank)], "rank")
        rows.append(list(map(int, fields[5:])))
        counts, = [v.split() for v in lines if v.startswith("POLYGONS ")]
        require(counts[1] == str(rank), "resident rank")
        polygons.append(list(map(int, counts[2:])))
        delivery, = [v.split() for v in lines if v.startswith("TENSORS ")]
        require(delivery[1] == str(rank), "moment rank")
        tensors.append(list(map(int, delivery[2:])))
        pair, = [v.split() for v in lines if v.startswith("PAIRED ")]
        require(pair[1] == str(rank), "paired rank")
        paired.append(list(map(int, pair[2:])))
    record = dict(tensors=tensors, paired=paired, nodes=expected_nodes, polygons=polygons,
                  shape=[mode, n, size, workers], ranks=rows, binding=binding, job=job,
                  source=Path("revision").read_text().strip(), binary=sha("drift-sites"),
                  affinity=sha("affinity.py"), script=sha("flux_moments.sh"), audit=sha("flux_moments.py"))
    print("verified flux moments", mode, *verify(record), max(r[0] for r in tensors), sum(r[2] for r in tensors))
    with (folder/"record.json").open("x") as f:
        json.dump(record, f, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    collect(Path(sys.argv[1]), sys.argv[2], *map(int, sys.argv[3:]))
