"""Locate gas frame differences in the retained B01 first-step flux ledgers."""

import argparse
from collections import defaultdict
import gzip
import json
import math
from pathlib import Path

from evolution_inputs import BOOSTS, sha
from oblique_wave import AMPLITUDE, primitive
from review_boost import undo_boost
from review_evolution import RawLines
from review_initial import BUDGET_LIMIT, number, require


TERMS = {
    "predictor_face_rate": (6, 14),
    "corrector_face_rate": (14, 22),
    "corrector_geometric_exchange": (30, 38),
    "accepted_exchange": (46, 54),
}
ZERO = (0.,) * 54


def trace(path, selection):
    native = selection["native"]
    require(native["returncode"] == 0 and native["timed_out"] is False
            and native["counts"].get("EVENT_STEP") == 1
            and sha(path.read_bytes()) == selection["compressed_sha256"], "exact completed first-step trace")
    snapshots, faces = [], {}
    dt = None
    with gzip.open(path, "rb") as source:
        stream = RawLines(source)
        for raw in iter(stream.line, b""):
            row = raw.split()
            if row[0] == b"SNAPSHOT":
                require(int(row[1]) == len(snapshots), "two ordered first-step snapshots")
                snapshots.append({})
            elif row[0] == b"CELL":
                cells = snapshots[-1]
                require(len(row) == 40 and row[1] not in cells, "one row per cell and snapshot")
                cells[row[1]] = tuple(map(number, row[11:17]))
            elif row[0] == b"EVENT_STEP":
                require(dt is None and len(row) == 16, "one certified interval")
                dt = number(row[14])
            elif row[0] == b"EVENT_EXCHANGE":
                key = (*row[1:3], *map(int, row[3:6]))
                require(len(row) == 60 and key not in faces, "one original exchange per periodic face")
                faces[key] = tuple(map(number, row[6:]))
        stream.finish(native)
    require(len(snapshots) == 2 and snapshots[0].keys() == snapshots[1].keys()
            and len(snapshots[0]) == 512 and dt is not None and dt > 0., "complete B01 first-step inventory")
    return snapshots, faces, dt


def cell_deltas(owners, keys, left, right, columns, weight, boost):
    before, after = columns
    terms = defaultdict(list)
    for key in keys:
        lo, hi, *_ = key
        if lo == hi:
            continue
        old = left.get(key, ZERO)[before:after]
        new = undo_boost(right.get(key, ZERO)[before:after][:5], boost)
        delta = [weight * (b - a) for a, b in zip(old, new)]
        terms[lo].append([-value for value in delta])
        terms[hi].append(delta)
    return {owner: tuple(math.fsum(col) for col in zip(*terms[owner])) if terms[owner] else (0.,) * 5
            for owner in owners}


def norms(deltas, volume, energy):
    return dict(mass=math.fsum(abs(q[0]) for q in deltas.values()) / volume,
                momentum=math.fsum(math.hypot(*q[1:4]) for q in deltas.values()) / (volume * AMPLITUDE),
                energy=math.fsum(abs(q[4]) for q in deltas.values()) / (volume * energy))


def measure(paths, job):
    old_case, new_case = (item["native"]["case"] for item in job["inputs"])
    require(old_case["wave"] == new_case["wave"] and old_case["boost"] == 0 and new_case["boost"] in BOOSTS
            and old_case["args"][:-1] == new_case["args"][:-1]
            and {k: v for k, v in old_case.items() if k not in ("boost", "args")}
                == {k: v for k, v in new_case.items() if k not in ("boost", "args")}
            and len({item["workflow"] for item in job["inputs"]}) == 2, "matched native first-step frame pair")
    boost = BOOSTS[new_case["boost"]]
    (old, left, dt), (new, right, shifted_dt) = [trace(path, item) for path, item in zip(paths, job["inputs"])]
    require(dt == shifted_dt and all(a.keys() == b.keys() for a, b in zip(old, new)), "same step and owners")
    keys = sorted(left.keys() | right.keys())
    unmatched = [key for key in keys if (left.get(key, ZERO)[1] > 0.) != (right.get(key, ZERO)[1] > 0.)]
    owners = old[0].keys()
    deltas = {term: cell_deltas(owners, keys, left, right, columns,
                               dt / 2 if term.endswith("_rate") else 1., boost)
              for term, columns in TERMS.items()}
    deltas["unmatched_corrector_face_rate"] = cell_deltas(
        owners, unmatched, left, right, TERMS["corrector_face_rate"], dt / 2, boost,
    )
    volume = math.fsum(cell[0] for cell in old[0].values())
    energy = primitive(0., 0., int(old_case["wave"] == "standing"))["energy_density"]
    residual = 0.
    closure = 0.
    applied = deltas["accepted_exchange"]
    for owner in owners:
        a, b = [snapshot[owner][1:] for snapshot in old]
        c, d = [undo_boost(snapshot[owner][1:], boost) for snapshot in new]
        apparent = [math.fsum((s, -p, -q, r)) for p, q, r, s in zip(b, c, a, d)]
        residual = max(residual, *(abs(x - y) / old[0][owner][0] for x, y in zip(apparent, applied[owner])))
        for k, value in enumerate(applied[owner]):
            terms = [deltas[term][owner][k] for term in TERMS if term != "accepted_exchange"]
            closure = max(closure, abs(value - math.fsum(terms)) / old[0][owner][0])
    require(max(residual, closure) <= BUDGET_LIMIT, "frame difference agrees with the retained gas exchanges")
    return dict(schema="m2c-b01-first-step-gas-flux-difference-v1", wave=old_case["wave"], boost=boost, dt=dt,
                native_workflows=[item["workflow"] for item in job["inputs"]],
                raw_sha256=[item["native"]["stdout_sha256"] for item in job["inputs"]],
                normalized_L1={name: norms(rows, volume, energy) for name, rows in deltas.items()},
                accepted_exchange_residual=residual, trapezoid_decomposition_residual=closure,
                unmatched_corrector_faces=len(unmatched),
                max_unmatched_corrector_area=max((max(left.get(k, ZERO)[1], right.get(k, ZERO)[1])
                                                  for k in unmatched), default=0.))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    job = json.loads(Path("job.json").read_bytes())
    facts = measure((Path("baseline.gz"), Path("boosted.gz")), job)
    with args.output.open("x") as stream:
        json.dump(facts, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
