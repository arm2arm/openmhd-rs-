"""Read a native gas snapshot and its checked DXID0001 companion."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

import numpy as np

# Also allow a flat REANA staging directory.
here = Path(__file__).resolve().parent
if not (here / "track.py").is_file():
    sys.path[:0] = [str(here.parent), str(here.parents[2])]
import judge
from track import order, require


def native(file, count, initial):
    """Check structure and hash the same open file used by judge.read."""
    require(file.seek(0, 2) == 8 * (6 + 23 * count), "native length")
    file.seek(0)
    a, steps, _, _, cells, particles = struct.unpack("<6d", file.read(48))
    require(count == cells == particles, "native counts")
    if initial:
        require(a == 1/64 and steps == 0, "initial epoch")
    file.seek(0)
    digest = sha256()
    for block in iter(lambda: file.read(1 << 20), b""):
        digest.update(block)
    file.seek(0)
    return digest.digest()


def read_tracked(path):
    """Add dark.ids in native row order. No fallback to position or row matching."""
    path = Path(path)
    origin = path.with_name("a-0.0156.bin")
    with path.with_suffix(".bin.ids").open("rb") as file:
        header = file.read(80)
        require(len(header) == 80, "short header")
        magic, n, first, current = struct.unpack("<8sQ32s32s", header)
        require(magic == b"DXID0001" and 0 < n <= 128**3, "format or count")
        data = file.read(4*n)
        require(len(data) == 4*n and file.read(33) == sha256(header + data).digest(),
                "length or checksum")
    ids = np.frombuffer(data, dtype="<u4")
    rows = order(ids, n+1)
    with origin.open("rb") as file:
        require(first == native(file, n, True), "initial bytes")
    if first == current:
        require(np.array_equal(rows, np.arange(n)), "initial order")
    with path.open("rb") as file:
        require(current == native(file, n, False), "snapshot bytes")
        state = judge.read(file)
    state["dark"]["ids"] = ids
    state["origin_sha256"] = first.hex()
    state["native_sha256"] = current.hex()
    return state


def audit(path):
    state = read_tracked(path)
    dark = state["dark"]
    ids = dark["ids"]
    rows = order(ids, len(ids)+1)
    values = np.column_stack((dark["mass"], dark["place"], dark["velocity"]))
    return dict(a=state["a"], steps=state["steps"], n=len(ids),
                changed_rows=int(np.count_nonzero(rows != np.arange(len(ids)))),
                origin_sha256=state["origin_sha256"], native_sha256=state["native_sha256"],
                ids_sha256=sha256(ids.tobytes()).hexdigest(),
                dark_in_id_order_sha256=sha256(values[rows].astype("<f8").tobytes()).hexdigest())


if __name__ == "__main__":
    print(json.dumps({file: audit(file) for file in sys.argv[1:]}, indent=2))
