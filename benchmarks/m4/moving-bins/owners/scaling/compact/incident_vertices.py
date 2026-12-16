"""Read the rank logs of a sparse polygon endpoint comparison."""
import hashlib
import json
from pathlib import Path
import sys


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def verify(record):
    mode, n, size, workers = record["shape"]
    require((mode, n, size, workers) in (("idle", 4, 4, 2), ("incident", 8, 4, 2),
                                       ("incident", 16, 8, 1)), "case")
    nodes = record["nodes"]
    require(nodes in (1, 2), "node count")
    binding = record["binding"]
    require(len(binding) == size and all(node == nodes*i//size and len(cpus) == workers
            for i, (node, cpus) in enumerate(binding))
            and len({(node, c) for node, cpus in binding for c in cpus}) == size*workers,
            "CPU placement")
    rows = record["ranks"]
    require(len(rows) == size and all(len(r) == 10 and all(type(k) is int and k >= 0
            for k in r) for r in rows), "rank row")
    require(sum(r[0] for r in rows) == n**3, "owner coverage")
    faces = rows[0][2]
    for i, (owned, stored, total, kept, vertices, planes, moved, baseline, ns, prior) in enumerate(rows):
        idle = mode == "idle" and i == size-1
        require((owned == 0) == (stored == 0) == (kept == 0) == idle, "idle rank")
        require(owned <= stored <= n**3 and total == faces > 0, "site or face coverage")
        require(0 <= kept <= total and vertices >= 3*kept and planes >= 3*vertices,
                "support coverage")
        require((kept == total) == (mode == "full"), "cut")
        require(min(moved, baseline, ns, prior) > 0, "measurement")
    polygons = record["polygons"]
    require(len(polygons) == size and all(len(r) == 3 and all(type(k) is int and k >= 0
            for k in r) for r in polygons), "polygon rows")
    for row, (kept, total, received) in zip(rows, polygons, strict=True):
        require((kept, total) == (row[3], faces), "resident polygons")
        direct = received-8*(size-1)
        require(0 <= direct <= 32*(size-1) and direct % 32 == 0
                and (direct == 0) == (kept == 0), "digest routes")
    paired = record["paired"]
    require(len(paired) == size and all(len(r) == 8 and all(type(k) is int and k >= 0
            for k in r) for r in paired), "paired rank row")
    require(sum(v[3] for v in paired) == faces, "publication coverage")
    require(len({(v[2], v[6]) for v in paired}) == 1, "disagreement on global path")
    published = sum(v[4] for v in paired)
    for row, counts in zip(rows, paired):
        owned, _, _, kept = row[:4]
        clips, wire, moments, produced, local, imported, retry, bodies = counts
        require(moments > 0 and moments % n**3 == 0 and retry <= 1, "moment census")
        require(clips <= n**3-owned and wire >= 8*(size-1)*((n**3+511)//512),
                "certificate census")
        require(produced <= kept and local+imported == published, "metric accounting")
        require((local == 0) == (owned == 0) == (bodies == 0), "idle publisher")
        require(owned > 0 or clips == 0, "idle receiver")
        require(imported+wire <= row[6], "unaccounted traffic")
    if mode != "full":
        require(faces <= sum(r[3] for r in rows) <= 2*faces, "global incidence")
    if n == 16:
        require(max(r[1] for r in rows) < n**3, "no reduction")
    return [max(r[1] for r in rows), faces, sum(r[6] for r in rows), sum(r[7] for r in rows)]


def collect(folder, mode, n, size, workers, job, expected_nodes):
    rows, binding, nodes, paired = [], [], {}, []
    polygons = []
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
        pair, = [v.split() for v in lines if v.startswith("PAIRED ")]
        require(pair[1] == str(rank), "paired rank")
        paired.append(list(map(int, pair[2:])))
    record = dict(paired=paired, nodes=expected_nodes, polygons=polygons,
                  shape=[mode, n, size, workers], ranks=rows, binding=binding, job=job,
                  source=Path("revision").read_text().strip(), binary=sha("drift-sites"),
                  affinity=sha("affinity.py"), script=sha("incident_vertices.sh"), audit=sha("incident_vertices.py"))
    print("verified incident polygons", mode, *verify(record))
    with (folder/"record.json").open("x") as f:
        json.dump(record, f, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    collect(Path(sys.argv[1]), sys.argv[2], *map(int, sys.argv[3:]))
