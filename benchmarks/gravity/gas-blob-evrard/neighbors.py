#!/usr/bin/env python3
"""Check archived periodic face counts and identify changed owner/image pairs.

The independent SciPy triangulation is a floating-point corroboration. The
native exact certification and physical stage ledger determine acceptance.
"""
import hashlib
from itertools import combinations, product
import json
from pathlib import Path
import sys

import numpy as np
import scipy
from scipy.spatial import Delaunay

from check import G, read


def keys(cells):
    n = len(cells)
    images = np.array(list(product((-1, 0, 1), repeat=3)))
    image_zero = next(i for i, image in enumerate(images) if not image.any())
    sites = np.array([c["site"] for c in cells])
    windings = np.array([c["winding"] for c in cells])
    replicated = (sites[None, :, :] + G["box"] * images[:, None, :]).reshape(-1, 3)
    probe = Delaunay(replicated)
    face_keys = set()
    for tetrahedron in probe.simplices:
        if not any(vertex // n == image_zero for vertex in tetrahedron):
            continue
        for a, b in combinations(map(int, tetrahedron), 2):
            ai, i = divmod(a, n)
            bi, j = divmod(b, n)
            if ai != image_zero and bi != image_zero:
                continue
            shift = images[bi] - images[ai] + windings[i] - windings[j]
            offset = tuple(map(int, shift))
            if i > j or (i == j and offset < (0, 0, 0)):
                i, j, offset = j, i, tuple(-x for x in offset)
            face_keys.add((i, j, *offset))
    return face_keys


def examine(path):
    case, _, frames, changes, _ = read(path)
    records = []
    previous = None
    for frame in frames:
        found = keys(frame["cells"])
        records.append(dict(time=frame["time"], native_face_count=frame["faces"],
            reconstructed_count=len(found), count_match=len(found) == frame["faces"],
            arrived=sorted(found-previous) if previous is not None else [],
            departed=sorted(previous-found) if previous is not None else []))
        previous = found
    return dict(case=case, scipy=scipy.__version__, representation="[low ID, high ID, lifted image x, y, z]",
                stdout_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                all_counts_match=bool(records) and all(f["count_match"] for f in records),
                native_stage_face_changes=changes, frames=records)


if __name__ == "__main__":
    result = examine(Path(sys.argv[1]))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["all_counts_match"] else 1)
