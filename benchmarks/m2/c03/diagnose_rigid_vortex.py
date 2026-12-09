"""Read the output-only ``--watch`` trace of the C03 driver and locate a pressure collapse.

Usage: diagnose_rigid_vortex.py WATCH_OUT OUT.json [STEP]

The trace holds the usual ``STAGE`` lines and, for every stage after the watch
start, ``WATCH_STAGE``, ``WATCH_CELL`` and ``WATCH_FACE`` lines (see
``write_watch`` in ``crates/mhd-vector-pot/examples/m2c-c03-initial.rs``).
The report checks that the watch reproduces the stage minimum pressure bit for
bit and that each watched cell's conserved change equals its face exchanges.
It then follows the cell with the lowest pressure at the last accepted step
(or STEP) back in time and splits its energy change into the face terms and
the magnetic ledger.
"""

import json
import struct
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

GAMMA = 5.0 / 3.0
RIGID = np.array([0.5, -0.25, 0.125])
# WATCH_CELL words.
POS, VOL, CONS, POT, PHI, FIELD, TARGET, TRANSFER, SPLIT, PREVIOUS = (
    slice(0, 3), 3, slice(4, 9), slice(9, 12), 12, slice(13, 16), slice(16, 19), slice(19, 22), slice(22, 30), 30)
SPLIT_NAMES = ("density", "vx", "vy", "vz", "total_energy", "kinetic", "magnetic", "pressure")
# WATCH_FACE words.
AREA, NORMAL, CENTROID, EXCHANGE = 0, slice(1, 4), slice(4, 7), slice(7, 15)


def number(word):
    return struct.unpack(">d", bytes.fromhex(word))[0]


def parse(path):
    stages, watch_stages = {}, {}
    cells = defaultdict(dict)  # (step, label) -> id -> record
    faces = defaultdict(lambda: defaultdict(list))  # (step, label) -> id -> faces
    with open(path) as stream:
        for line in stream:
            w = line.split()
            if not w:
                continue
            if w[0] == "STAGE":
                v = [number(x) for x in w[6:]]
                stages[(int(w[1]), w[2])] = dict(t0=v[0], t1=v[1], dt=v[2], limit=v[3], min_density=v[7],
                                                 min_pressure=v[8], min_pressure_word=w[6 + 8])
            elif w[0] == "WATCH_STAGE":
                watch_stages[(int(w[1]), w[2])] = dict(cells=int(w[3]), min_pressure_word=w[4])
            elif w[0] == "WATCH_CELL":
                v = np.array([number(x) for x in w[8:]])
                cells[(int(w[1]), w[2])][w[4]] = dict(role=w[3], winding=tuple(map(int, w[5:8])), v=v)
            elif w[0] == "WATCH_FACE":
                v = np.array([number(x) for x in w[10:]])
                faces[(int(w[1]), w[2])][w[3]].append(dict(handle=int(w[4]), sign=int(w[5]), peer=w[6],
                                                          image=tuple(map(int, w[7:10])), v=v))
    return stages, watch_stages, cells, faces


def face_increment(face_list):
    """Conserved increment of the owner: positive exchanges leave the canonical left (sign +1)."""
    return -sum(f["sign"] * f["v"][EXCHANGE] for f in face_list)


def face_internal(outflow, velocity):
    """One face's share of the change in internal plus magnetic energy, E - rho v^2/2.

    Linearised about the cell's previous velocity: -dE + v.dm - |v|^2/2 drho, with
    the owner's increment d = -outflow. Matter crossing at the cell's own velocity
    and specific energy contributes nothing.
    """
    q = np.asarray(outflow, float)
    v = np.asarray(velocity, float)
    return float(-q[4] + v @ q[1:4] - 0.5 * (v @ v) * q[0])


def checks(stages, watch_stages, cells, faces):
    minimum = all(watch_stages[k]["min_pressure_word"] == stages[k]["min_pressure_word"] for k in watch_stages)
    worst = 0.0
    tested = 0
    for (step, label), group in cells.items():
        old = cells.get((step - 1, "corrector"), {})
        for cid, record in group.items():
            if record["role"] == "nb" or cid not in old:
                continue
            delta = record["v"][CONS] - old[cid]["v"][CONS]
            predicted = face_increment(faces[(step, label)][cid])[:5]
            scale = np.abs(old[cid]["v"][CONS]) + 1e-300
            worst = max(worst, float(np.max(np.abs(delta - predicted) / scale)))
            tested += 1
    return dict(stage_minimum_reproduced=minimum, stages=len(watch_stages),
                face_balance_cells=tested, face_balance_worst_relative=worst)


def history(cells, faces, cid, steps):
    rows = []
    for step in steps:
        for label in ("predictor", "corrector"):
            record = cells.get((step, label), {}).get(cid)
            if record is None:
                continue
            v = record["v"]
            row = dict(step=step, stage=label, role=record["role"],
                       **{k: float(x) for k, x in zip(SPLIT_NAMES, v[SPLIT])},
                       volume=float(v[VOL]), field=v[FIELD].tolist(), potential=v[POT].tolist(),
                       magnetic_transfers=v[TRANSFER].tolist(), previous_pressure=float(v[PREVIOUS]))
            face_list = faces.get((step, label), {}).get(cid)
            old = cells.get((step - 1, "corrector"), {}).get(cid)
            if face_list and old is not None:
                V = v[VOL]
                increment = face_increment(face_list)
                ov = old["v"]
                kinetic = lambda r: r[SPLIT][5] * r[VOL]
                magnetic = lambda r: r[SPLIT][6] * r[VOL]
                d_total = v[CONS][4] - ov[CONS][4]
                d_kinetic = kinetic(v) - kinetic(ov)
                d_magnetic = magnetic(v) - magnetic(ov)
                row["budget"] = dict(
                    total_energy_from_faces=float(increment[4]), total_energy_change=float(d_total),
                    kinetic_change=float(d_kinetic), magnetic_change=float(d_magnetic),
                    internal_change=float(d_total - d_kinetic - d_magnetic),
                    internal_before=float(ov[CONS][4] - kinetic(ov) - magnetic(ov)),
                    internal_after=float(v[CONS][4] - kinetic(v) - magnetic(v)),
                    mass_change=float(v[CONS][0] - ov[CONS][0]),
                )
                velocity = ov[SPLIT][1:4]
                row["faces"] = [dict(peer=f["peer"], image=f["image"], sign=f["sign"], area=float(f["v"][AREA]),
                                     outward_normal=f["v"][NORMAL].tolist(),
                                     outflow=(f["sign"] * f["v"][EXCHANGE]).tolist(),
                                     internal_magnetic_change=face_internal(f["sign"] * f["v"][EXCHANGE], velocity))
                                for f in face_list]
            rows.append(row)
    return rows


def main(path, target, step=None):
    stages, watch_stages, cells, faces = parse(path)
    steps = sorted({s for s, _ in watch_stages})
    last = step or max(s for s, l in stages if l == "corrector")
    group = cells[(last, "corrector")]
    failing = min(group, key=lambda c: group[c]["v"][SPLIT][7])
    record = group[failing]
    v = record["v"]
    position = v[POS]
    t = stages[(last, "corrector")]["t1"]
    neighbours = [f["peer"] for f in faces[(last, "corrector")][failing]]
    report = dict(
        schema="openmhd-c03-rigid-vortex-watch-v1",
        source=Path(path).name,
        checks=checks(stages, watch_stages, cells, faces),
        last_step=last,
        time=t,
        cell=dict(id=failing, role=record["role"], position=position.tolist(), winding=record["winding"],
                  # The rest frame moves with -RIGID relative to the laboratory (fixed-run) frame.
                  laboratory_position=((position + RIGID * t) % 1.0).tolist(),
                  **{k: float(x) for k, x in zip(SPLIT_NAMES, v[SPLIT])}),
        neighbours=neighbours,
        history=history(cells, faces, failing, steps),
        neighbour_histories={n: history(cells, faces, n, steps[-6:]) for n in neighbours},
        minimum_pressure=[dict(step=s, stage=l, value=stages[(s, l)]["min_pressure"])
                          for (s, l) in sorted(stages) if s in steps],
    )
    Path(target).write_text(json.dumps(report, indent=1) + "\n")
    return report


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else None)
