"""Verify the paired local and replicated supported geometry record from every rank."""
import json
from pathlib import Path
import sys

from geometry_sample import require, sha

SOURCE = "6973b5e660a81349a8f37419e72f7506c36f96ee"
DIRECT = "4435e77a66ebf8e19ca46f32a26f5c1ad2f80388"
CASES = (
    "irregular 8 1 1",
    "product 1 4 1",
    "product 4 4 1",
    "irregular 2 4 1",
    "irregular 8 2 1",
    "irregular 8 4 1",
    "irregular 8 4 2",
    "irregular 8 8 1",
    "irregular 16 4 1",
    "irregular 16 8 1",
)
DIRECT_CASES = CASES + ("product 16 8 1", "product 16 4 2")
FIELDS = ("cells", "faces", "total", "supports", "imported", "body", "peer",
          "received", "control", "ns", "control_ns")


def scan(folder, kind, side, ranks, workers, job):
    rows, nodes = [], {}
    for rank in range(ranks):
        stem = folder/f"rank-{rank}"
        log = stem.with_suffix(".log").read_text().splitlines()
        binding, = [json.loads(v[8:]) for v in log if v.startswith("binding ")]
        line, = [v for v in stem.with_suffix(".txt").read_text().splitlines()
                 if v.startswith("PATCH ")]
        values = line.split()
        require(values[:5] == ["PATCH", kind, str(side), str(workers), str(rank)], "rank identity")
        row = dict(zip(FIELDS, map(int, values[5:]), strict=True))
        row.update(rank=rank, cpus=binding["cpus"], node=nodes.setdefault(binding["node"], len(nodes)))
        rows.append(row)
    return dict(job=job, case=f"{kind} {side} {ranks} {workers}", rows=rows,
                source=Path("revision").read_text().strip(), verifier=sha(Path(__file__)),
                binary=sha(Path("driver")))


def verify(case):
    require((case["source"] == SOURCE and case["case"] in CASES) or
            (case["source"] == DIRECT and case["case"] in DIRECT_CASES), "campaign")
    kind, *dims = case["case"].split()
    side, ranks, workers = map(int, dims)
    n = side**3
    rows = case["rows"]
    require(len(rows) == ranks and all(set(r) == set(FIELDS) | {"node", "cpus", "rank"}
                                       for r in rows), "incomplete rank report")
    require([r["rank"] for r in rows] == list(range(ranks)), "rank order")
    require(all(type(r[k]) is int and r[k] >= 0 for r in rows for k in FIELDS), "negative count")
    require(all(r["node"] == i*min(2, ranks)//ranks and len(r["cpus"]) == workers
                and r["ns"] > 0 and r["control_ns"] > 0 for i, r in enumerate(rows))
            and len({(r["node"], c) for r in rows for c in r["cpus"]}) == ranks*workers, "binding")
    total, = {r["total"] for r in rows}
    require(total > 0 and sum(r["cells"] for r in rows) == n and
            all(r["cells"] in (n//ranks, -(-n//ranks)) for r in rows), "ownership")
    require(total <= sum(r["faces"] for r in rows) <= 2*total, "face coverage")
    for r in rows:
        local = r["cells"]
        require((local == 0) == (r["faces"] == 0) == (r["supports"] == 0)
                and r["faces"] <= total and r["supports"] >= 9*r["faces"], "support inventory")
        if kind == "product":
            require(total == 3*n and r["supports"] == 28*r["faces"] and
                    all(r[k] == 0 for k in ("body", "peer", "received", "control", "imported")),
                    "product shortcut")
        else:
            require(r["body"] == 216*n and r["imported"] <= n-local and
                    (ranks == 1 or 0 < r["imported"] and r["control"] > 0), "remote certificates")
            headers = 8*(ranks-1)*((n+511)//512)
            require(r["peer"] >= headers+16*r["imported"] and
                    r["received"] == 233*(n-local)+headers+r["peer"], "receive accounting")
    return dict(max_cells=max(r["cells"] for r in rows), max_faces=max(r["faces"] for r in rows),
                faces=total, support_planes=sum(r["supports"] for r in rows),
                received=sum(r["received"] for r in rows), control=sum(r["control"] for r in rows))


def summarize(records):
    require(len({r["source"] for r in records}) == 1, "source identity")
    expected = DIRECT_CASES if records[0]["source"] == DIRECT else CASES
    require(sorted(r["case"] for r in records) == sorted(expected), "incomplete matrix")
    require(len({r["job"] for r in records}) == len(expected) and
            len({(r["binary"], r["verifier"]) for r in records}) == 1, "build or job identity")
    result = {r["case"]: verify(r) for r in records}
    previous, faces = {}, {}
    for record in records:
        kind, side, ranks, _ = record["case"].split()
        total = result[record["case"]]["faces"]
        require(faces.setdefault((kind, side), total) == total, "face count across cuts")
        rows = [tuple(r[k] for k in FIELDS if not k.endswith("ns")) for r in record["rows"]]
        require(previous.setdefault((kind, side, ranks), rows) == rows, "hybrid inventory")
    return result


def compare(previous, current):
    """Match both catalogues across builds, excluding timing and placement."""
    for records, source in ((previous, SOURCE), (current, DIRECT)):
        require(all(r["source"] == source for r in records), "trial order")
        summarize(records)
    now = {r["case"]: r["rows"] for r in current}
    for record in previous:
        for old, new in zip(record["rows"], now[record["case"]], strict=True):
            require(all(old[k] == new[k] for k in FIELDS if not k.endswith("ns")),
                    "changed count or traffic between builds")


if __name__ == "__main__":
    path = Path(sys.argv[1])
    record = scan(path, sys.argv[2], *map(int, sys.argv[3:]))
    print(verify(record))
    (path/"record.json").write_text(json.dumps(record, allow_nan=False)+"\n")
