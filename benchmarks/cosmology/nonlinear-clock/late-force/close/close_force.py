"""Geometry-selected periodic Ewald targets for the archived a = 1 state."""
import argparse
import json
import math
from pathlib import Path
import sys

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ewald import BOX, G, RADIUS, SOURCE, SPLITS, ewald, read_catalogue, tail_bound


PARTS = tuple(f"close-{i}" for i in range(5)) + ("dense-0",)


def groups(positions, box, radius, rank, take):
    """Use physical separations. Exclude self at rank zero and break ties by ID."""
    n = len(positions)
    if (positions.shape != (n, 3) or not np.isfinite(positions).all()
            or np.any(positions < 0) or np.any(positions >= box)
            or not 0 < radius < box / 2 or not 0 < rank < n or take < 1):
        raise ValueError("invalid catalogue or support")
    tree = cKDTree(positions, boxsize=box)
    distances = tree.query(positions, k=[2, rank + 1])[0]
    if np.any(distances[:, 0] <= 0):
        raise ValueError("coincident particles")
    pairs = tree.query_pairs(radius, output_type="ndarray")
    delta = positions[pairs[:, 0]] - positions[pairs[:, 1]]
    delta -= box * np.rint(delta / box)
    pairs = pairs[np.linalg.norm(delta, axis=1) < radius]
    counts = np.bincount(pairs.ravel(), minlength=n)
    close = np.flatnonzero(counts)
    others = np.flatnonzero(counts == 0)
    if len(others) < take:
        raise ValueError("too few non-overlapping particles")
    order = np.lexsort((others, distances[others, 1]))
    dense = np.sort(others[order[:take]])

    def rows(indices):
        return [[int(i + 1), *distances[i].tolist(), int(counts[i])] for i in indices]

    return dict(close=rows(close), dense=rows(dense))


def select(positions):
    manifest = groups(positions, BOX, RADIUS, 32, 128)
    if len(manifest["close"]) != 2339 or sum(row[3] for row in manifest["close"]) != 2394:
        raise ValueError("changed close-pair census")
    return dict(source=SOURCE, **manifest)


def indices(manifest, part):
    if part not in PARTS or manifest["source"] != SOURCE:
        raise ValueError("wrong snapshot or part")
    group, number = part.split("-")
    indices = np.array([row[0] - 1 for row in manifest[group]], dtype=np.int64)
    if np.any(np.diff(indices) <= 0) or np.any(indices < 0):
        raise ValueError("invalid target IDs")
    return np.array_split(indices, 5 if group == "close" else 1)[int(number)]


def measure(alpha, part):
    ids, mass, positions = read_catalogue(Path("initial.csv"))
    targets = indices(json.loads(Path("targets.json").read_text()), part)
    modes = SPLITS[alpha]
    bound = tail_bound(alpha, modes)
    if not 0 <= bound < 1e-10:
        raise ValueError("excessive Ewald truncation bound")
    total = math.fsum(mass)
    unit = G * total / BOX**2
    field, nearest, count = ewald(positions / BOX, mass / total, targets,
                                  alpha, modes, RADIUS / BOX)
    return dict(source=SOURCE, part=part, alpha=alpha, modes=modes, g_unit=unit,
                tail_bound=bound,
                records=[[int(ids[i]), float(nearest[j] * BOX), int(count[j]),
                          *(field[j] * unit).tolist()] for j, i in enumerate(targets)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["select", "4", "6"])
    parser.add_argument("argument", help="snapshot CSV for selection or target part for a split")
    args = parser.parse_args()
    if args.action == "select":
        result = select(read_catalogue(Path(args.argument))[2])
    else:
        result = measure(int(args.action), args.argument)
    print(json.dumps(result, sort_keys=True, allow_nan=False, indent=2))
