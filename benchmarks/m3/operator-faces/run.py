"""Collect the operator view inventory alongside the existing restart records."""
import gzip
import json
import os
from pathlib import Path
import sys

from allocation import launch, require, rows, sha


def mode_for(stage, variant):
    if stage == "serial" or variant == "control":
        return "control"
    return "shared" if variant == "distributed" else "audit"


def metrics(lines, rank, stage, mode):
    first, end = {"serial": (0, 0), "prefix": (0, 2), "resume": (2, 16)}[stage]
    measured = []
    for tag in ("OPFACES", "OPENFACES"):
        expected = [i for i in range(1, end-first+1)
                    if tag == "OPFACES" or i+first in (5, 9, 13)]
        data = [s.split() for s in lines if s.startswith(tag + " ")]
        require([int(s[2]) for s in data] == expected, "face inventory coverage")
        for row in data:
            require(len(row) == 8 and int(row[1]) == rank, "face inventory identity")
            total, capacity, width, shared, used = map(int, row[3:])
            require(total > 0 and width > 0 and 0 <= used <= total, "metric counts")
            require(shared == int(mode != "control"), "wrong surface table")
            require(capacity == 0 if shared else capacity >= total, "metric allocation")
            require(mode == "audit" or used == 0, "unexpected access bitset")
            measured.append((tag, int(row[2])+first, total, capacity, width, used))
    require(len(measured) == len(lines), "extra metric inventory")
    return measured


def main():
    name, side, stage, method, prefix, reader, variant = sys.argv[1:]
    mode = mode_for(stage, variant)
    os.environ.update(MHD_REBUILD=variant, MHD_OPERATOR=mode)
    launch(name, int(side), stage, method, prefix, int(reader))
    path = Path("records.gz")
    doc = json.loads(gzip.decompress(path.read_bytes()))
    doc.update(assembly=variant, operator=mode)
    for i, rank in enumerate(doc["ranks"]):
        log = Path(f"run-{i}.log")
        rank["parent"] = rows(log, "PARENT")
        rank["operator"] = rows(log, "OPFACES") + rows(log, "OPENFACES")
        metrics(rank["operator"], i, stage, mode)
        require(len(rank["parent"]) == int(stage == "resume"), "parent restore count")
    if name == "idle":
        require(doc["ranks"][int(reader)]["parent"][0].split()[5] == "0", "idle reader")
    packed = json.dumps(doc, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
    path.write_bytes(gzip.compress(packed, mtime=0))
    print("CHECKED", name, sha(packed), flush=True)


if __name__ == "__main__":
    main()
