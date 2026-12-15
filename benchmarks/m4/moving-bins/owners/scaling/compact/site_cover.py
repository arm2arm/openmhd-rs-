"""Audit periodic site discovery against the independent supported geometry."""
import json
from pathlib import Path
import sys

from geometry_sample import require, sha

SOURCE = "57d6f208fdaba493ea6103c19289dbc82def6e46"
CASES = (
    "product 1 4 1",
    "product 4 4 1",
    "irregular 8 1 1",
    "irregular 8 2 1",
    "irregular 8 4 1",
    "irregular 8 4 2",
    "irregular 8 8 1",
    "irregular 16 4 1",
    "irregular 16 8 1",
    "product 16 8 1",
    "product 32 8 1",
    "product 64 8 1",
)
FIELDS = ("cells", "resident", "required", "bins", "rounds", "faces", "contacts", "received", "ns")


def scan(folder, kind, side, ranks, workers, job):
    rows, nodes = [], {}
    for rank in range(ranks):
        stem = folder/f"rank-{rank}"
        log = stem.with_suffix(".log").read_text().splitlines()
        binding, = [json.loads(v[8:]) for v in log if v.startswith("binding ")]
        line, = [v for v in stem.with_suffix(".txt").read_text().splitlines()
                 if v.startswith("SITES ")]
        values = line.split()
        require(values[:5] == ["SITES", kind, str(side), str(workers), str(rank)], "rank identity")
        row = dict(zip(FIELDS, map(int, values[5:]), strict=True))
        row.update(rank=rank, cpus=binding["cpus"], node=nodes.setdefault(binding["node"], len(nodes)))
        rows.append(row)
    return dict(job=job, case=f"{kind} {side} {ranks} {workers}", rows=rows,
                source=Path("revision").read_text().strip(), verifier=sha(Path(__file__)),
                binary=sha(Path("driver")))


def verify(case):
    require(case["source"] == SOURCE and case["case"] in CASES, "campaign")
    kind, *dims = case["case"].split()
    side, ranks, workers = map(int, dims)
    n = side**3
    rows = case["rows"]
    require(len(rows) == ranks and all(set(r) == set(FIELDS) | {"node", "cpus", "rank"}
                                       for r in rows), "incomplete rank report")
    require([r["rank"] for r in rows] == list(range(ranks)), "rank order")
    require(all(type(r[k]) is int and r[k] >= 0 for r in rows for k in FIELDS), "negative count")
    require(all(r["node"] == i*min(2, ranks)//ranks and len(r["cpus"]) == workers
                and r["ns"] > 0 for i, r in enumerate(rows))
            and len({(r["node"], c) for r in rows for c in r["cpus"]}) == ranks*workers, "binding")
    require(sum(r["cells"] for r in rows) == n and
            all(r["cells"] in (n//ranks, -(-n//ranks)) for r in rows), "ownership")
    for r in rows:
        local = r["cells"]
        require(local <= r["required"] <= r["resident"] <= n and
                bool(local) == bool(r["resident"]) == bool(r["faces"]), "site coverage")
        require(r["bins"] == side and r["rounds"] == 1, "unexpected cover")
        require(r["contacts"] >= r["faces"]*9, "support inventory")
        if kind == "product":
            require(r["contacts"] == r["faces"]*28, "product vertex contacts")
        # One sealed directory row per producer, plus the 25-byte MPI
        # row wrapper. The direct exchange adds one size per remote peer.
        remote = r["resident"] - local
        fixed = (185*(ranks-1) + 4*(n-local))*r["rounds"] + 8*(ranks-1)
        peers, excess = divmod(r["received"]-fixed-56*remote, 120)
        require(not excess and int(remote > 0) <= peers <= min(remote, ranks-1), "site framing")
    return dict(max_sites=max(r["resident"] for r in rows), max_required=max(r["required"] for r in rows),
                contacts=sum(r["contacts"] for r in rows), received=sum(r["received"] for r in rows),
                full_coordinate_bytes=48*n*(ranks-1), max_ns=max(r["ns"] for r in rows))


def summarize(records):
    require(sorted(r["case"] for r in records) == sorted(CASES), "incomplete matrix")
    require(len({r["job"] for r in records}) == len(CASES) and
            len({(r["binary"], r["verifier"]) for r in records}) == 1, "build or job identity")
    result = {r["case"]: verify(r) for r in records}
    previous = {}
    for record in records:
        kind, side, ranks, _ = record["case"].split()
        rows = [tuple(r[k] for k in FIELDS if k != "ns") for r in record["rows"]]
        require(previous.setdefault((kind, side, ranks), rows) == rows, "hybrid inventory")
    return result


if __name__ == "__main__":
    path = Path(sys.argv[1])
    record = scan(path, sys.argv[2], *map(int, sys.argv[3:]))
    print(verify(record))
    (path/"record.json").write_text(json.dumps(record, allow_nan=False)+"\n")
