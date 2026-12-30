"""ID-based cross-code and cross-resolution reductions of verified trajectories."""
from collections import Counter
import gzip
from hashlib import sha256
import json
from math import log
from pathlib import Path
import struct
import sys

import numpy as np

from cosmic_groups import require
from lineage import Overlap, away, epoch, native, unpack
from measure import ORIGINS, strict_floors

EPOCHS = {0: 1/21, 1: 1/11}
HISTORICAL = {
    0: "8045511533eceff2d178076ca39bce408e636bcbb7a73d8d6fea2e0b124db10e",
    1: "5e0786b6960c32efd134667db5bce4db883490ede6102213acf9146eabe798cb",
}


def digest(raw):
    return sha256(raw).hexdigest()


def read(path):
    return json.loads(Path(path).read_bytes())


def load(code, k, side):
    name = f"{code}-{k}-{side}"
    state = read(name+".json")
    if code == "native":
        require(state["opening_digest"] == ORIGINS[side] and state["restart_equal"],
                "trajectory binding")
        state = state["frames"][str(k)]
        require(state["a"] == EPOCHS[k], "native clock")
    require(state["index"] == k and state["side"] == side, "wrong sample")
    epoch(EPOCHS[k], state["a"])
    labels = unpack(state["mapping"], name+".gz")
    require(len(labels) == side**3, "missing particle")
    return state, labels


def phase(code, k, side, record):
    packed = Path(f"{code}-{k}-{side}.phase.gz").read_bytes()
    require(digest(packed) == record["phase_sha256"], "compressed phase coordinates")
    raw = gzip.decompress(packed)
    require(digest(raw) == record["uncompressed"], "phase coordinates")
    values = np.frombuffer(raw, "<f8").reshape(side**3, 6)
    require(np.isfinite(values).all(), "coordinates")
    return values


def pairs(counts):
    return sum(v*(v-1)//2 for v in counts.values())


def coincident(left, right):
    """Pairs connected by any chain in both catalogues. Singletons add zero."""
    same = pairs(Counter(zip(left.tolist(), right.tolist(), strict=True)))
    a, b = [pairs(Counter(group.tolist())) for group in (left, right)]
    union = a+b-same
    return dict(both=same, native_only=a-same, reference_only=b-same,
                shared_over_union=same/union if union else None)


def displacement(left, right):
    def stats(x):
        square = (x*x).sum(axis=1)
        return dict(rms=float(np.mean(square)**.5), maximum=float(np.max(square)**.5))
    return dict(comoving_mpc_h=stats(away(left[:, :3]-right[:, :3])),
                shifted_mpc_h=stats(away(left[:, :3]-np.roll(right[:, :3], 1, axis=0))),
                canonical_km_s=stats(left[:, 3:]-right[:, 3:]))


def same_grid(k, side):
    a, la = load("native", k, side)
    b, lb = load("ref", k, side)
    epoch(a["a"], b["a"])
    require(a["particle_mass"] == b["particle_mass"], "dark mass")
    delta = displacement(phase("native", k, side, a), phase("ref", k, side, b))
    if side == 32:
        old = Path("original.bin").read_bytes()
        clock, _ = native(old, side**3, False)
        require(clock == EPOCHS[k] and struct.unpack_from("<d", old, 8)[0] == [56, 89][k],
                "original coarse header")
        historical = digest(old)
    else:
        historical = HISTORICAL[k]
    return dict(index=k, side=side, native_a=a["a"], reference_a=b["a"],
                log_time_gap=abs(log(a["a"]/b["a"])), native_sha256=a["state"],
                original_sha256=historical, identical_original=a["state"] == historical,
                phase=delta, connected_pairs=coincident(la, lb),
                singletons=[a["singletons"], b["singletons"]],
                largest=[a["largest"], b["largest"]])


def grids(code, k):
    source = read("initial.json")
    parent = unpack(source["mapping"], "initial.gz")
    a, la = load(code, k, 32)
    b, lb = load(code, k, 64)
    epoch(a["a"], b["a"])
    masses = (a["particle_mass"], b["particle_mass"])
    for side, m in zip((32, 64), masses):
        opening = source["openings"][str(side)]
        require(opening["origin"] == ORIGINS[side] and m == opening["particle_mass"],
                "different opening mass")
    overlap = Overlap(la, lb, parent)
    # The complete table is partitioned by whether a particle belongs to a non-singleton
    # group. This diagnostic keeps the existing catalogue floors unchanged.
    categories = [[0, 0], [0, 0]]
    for (c, f), amount in overlap.table.items():
        categories[int(overlap.coarse[c] > 1)][int(overlap.fine[f] > 1)] += amount
    require(sum(sum(row) for row in categories) == 64**3, "full count")
    selections = {}
    for cut in (64, 100):
        nominal = overlap.selection(cut, 8*cut)
        exact = overlap.selection(*strict_floors(cut, *masses))
        selections[cut] = dict(nominal=nominal, strict=exact)
    return dict(code=code, index=k, a=[a["a"], b["a"]], non_singleton_matrix=categories,
                nonempty_overlaps=len(overlap.table), selections=selections)


def cost(side):
    current = read(f"native-{side}.json")
    require(current["restart_equal"] and current["side"] == side, "incomplete run")
    rows = [line.split() for line in Path("historical.tsv").read_text().splitlines()]
    old = {z: next(row for row in rows if row[0] == f"{1/(1+z):.6f}")
           for z in [20, 10, 4, 2, 0]}
    seconds = current["live"]["seconds"]
    steps = current["frames"]["1"]["steps"]
    per_step = seconds/steps
    projections = {}
    for z, row in old.items():
        count = int(row[1])
        projections[z] = dict(original_steps=count, original_seconds=float(row[12]),
                              estimated_seconds=count*per_step,
                              remaining_seconds=max(0, count-steps)*per_step)
    return dict(side=side, steps=steps, seconds=seconds, seconds_per_step=per_step,
                source_costs=current["setup"], projections=projections)


if __name__ == "__main__":
    command, *args = sys.argv[1:]
    if command == "same":
        result = same_grid(*map(int, args))
    elif command == "resolution":
        result = grids(args[0], int(args[1]))
    elif command == "cost":
        result = cost(int(args[0]))
    else:
        raise ValueError(command)
    print(json.dumps(result, indent=2, allow_nan=False))
