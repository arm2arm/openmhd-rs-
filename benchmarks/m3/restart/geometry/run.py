"""One parent comparison in a clean Slurm directory."""
import gzip
import json
import os
from pathlib import Path
import sys

from allocation import launch, require, rows, sha


def work(ranks, side, variant):
    """Check all ranks, including ranks assigned zero Voronoi clips."""
    entries = []
    for i, rank in enumerate(ranks):
        records = rank["parent"]
        if variant in ("control", "fresh"):
            require(not records, "unrequested parent exchange")
            continue
        require(len(records) == 1, "parent report count")
        row = records[0].split()
        require(len(row) == 14 and row[:2] == ["PARENT", str(i)], "parent rank")
        flag, cells, faces, clips, solves, total, planes, kept, size, *times = map(int, row[2:])
        require(flag == int(variant == "audit") and cells == total == side**3, "parent identity")
        require(faces > cells and planes >= kept > 0 and size > 0, "irregular certificates")
        require(all(t > 0 for t in times), "phase time")
        for count, n in ((clips, cells), (solves, faces)):
            require(count in (n//len(ranks), -(-n//len(ranks))), "balanced assignment")
        entries.append((clips, solves, (cells, faces, planes, kept, size), times))
    if entries:
        require(len({x[2] for x in entries}) == 1, "parent work agreement")
        require(tuple(map(sum, zip(*(x[:2] for x in entries)))) == entries[0][2][:2],
                "one producer per cell and face")
    return entries


def main():
    name, side, stage, method, prefix, reader, variant = sys.argv[1:]
    os.environ["MHD_REBUILD"] = variant
    launch(name, int(side), stage, method, prefix, int(reader))
    path = Path("records.gz")
    doc = json.loads(gzip.decompress(path.read_bytes()))
    doc["assembly"] = variant
    for i, rank in enumerate(doc["ranks"]):
        rank["parent"] = rows(Path(f"run-{i}.log"), "PARENT")
    if not doc.get("rejection"):
        entries = work(doc["ranks"], int(side), variant)
        if name == "idle":
            require(entries[int(reader)][0] == 0, "idle clip reader")
    packed = json.dumps(doc, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
    path.write_bytes(gzip.compress(packed, mtime=0))
    print("CHECKED", name, sha(packed), flush=True)


if __name__ == "__main__":
    main()
