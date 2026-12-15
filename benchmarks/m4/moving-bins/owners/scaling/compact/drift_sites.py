"""Read the rank logs of a two-node distributed endpoint comparison."""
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
    require((mode, n, size, workers) in (("idle", 4, 4, 2), ("full", 16, 8, 1),
                                       ("incident", 16, 8, 1)), "case")
    binding = record["binding"]
    require(len(binding) == size and all(node == 2*i//size and len(cpus) == workers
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
    if mode != "full":
        require(faces <= sum(r[3] for r in rows) <= 2*faces, "global incidence")
    if n == 16:
        require(max(r[1] for r in rows) < n**3, "no reduction")
    return [max(r[1] for r in rows), faces, sum(r[6] for r in rows), sum(r[7] for r in rows)]


def collect(folder, mode, n, size, workers, job):
    rows, binding, nodes = [], [], {}
    for rank in range(size):
        stem = folder/f"rank-{rank}"
        log = stem.with_suffix(".log").read_text().splitlines()
        info, = [json.loads(v[8:]) for v in log if v.startswith("binding ")]
        binding.append([nodes.setdefault(info["node"], len(nodes)), info["cpus"]])
        lines = stem.with_suffix(".txt").read_text().splitlines()
        fields, = [v.split() for v in lines if v.startswith("DRIFT ")]
        require(fields[:5] == ["DRIFT", mode, str(n), str(workers), str(rank)], "rank")
        rows.append(list(map(int, fields[5:])))
    record = dict(shape=[mode, n, size, workers], ranks=rows, binding=binding, job=job,
                  source=Path("revision").read_text().strip(), binary=sha("driver"),
                  affinity=sha("affinity.py"), script=sha("drift_sites.sh"), audit=sha("drift_sites.py"))
    print("verified drift", mode, *verify(record))
    with (folder/"record.json").open("x") as f:
        json.dump(record, f, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    collect(Path(sys.argv[1]), sys.argv[2], *map(int, sys.argv[3:]))
