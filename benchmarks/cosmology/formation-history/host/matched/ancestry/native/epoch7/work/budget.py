"""Reapply the original binary energy and entropy checks along the continuation."""
from math import fsum
from pathlib import Path
import struct
import json

import numpy as np

from audit import ledger
from cosmic_groups import require
from fields import regions
from lineage import tracked, unpack
from measure import ORIGINS
from opening import digest, gas_totals, read

EPOCHS = (1/8, 1/6, .2, .25, 1/3, .4)


def reference(side, mass):
    view, matched = read("view.json"), read("target.json")
    require(view["index"] == matched["index"] == 7 and matched["qualifies"] and
            view["side"] == side and view["particle_mass"] == mass, "reference")
    pair, = matched["selections"]["100"]["nominal"]["pairs"]
    key = "coarse" if side == 32 else "fine"
    leader = pair[key+"_id"]
    members = unpack(view["mapping"], "view.gz") == leader-side**3-1
    require((leader, int(members.sum())) == {32: (33207, 121), 64: (265623, 939)}[side]
            and pair[key+"_count"] == members.sum(), "007 members")
    return members


def check(folder, side, expected=None, epochs=EPOCHS):
    initial = (folder/"opening.bin").read_bytes()
    first = read("initial.json")
    require(digest(initial) == first["origin"] == ORIGINS[side] and
            gas_totals(initial, side, True)[-1] == first["sums"], "initial energy")
    box = folder/"box"
    require((box/"motion.txt").read_text().strip() == "gas-collapsing", "motion")
    history = (box/"history.tsv").read_text().splitlines()
    if expected:
        require(history == expected["history"] and expected["restart_equal"] and
                expected["plan"]["kind"] == "native" and expected["plan"]["side"] == side,
                "original run")
    rows = np.array([list(map(float, s.split())) for s in history])
    require(np.isfinite(rows).all() and (np.diff(rows[:, 1]) > 0).all(), "step history")
    frames = []
    for k, a in enumerate(epochs):
        path = box/f"a-{a:.4f}.bin"
        raw = path.read_bytes()
        ids = Path(str(path)+".ids").read_bytes()
        value, dm, sequence = tracked(initial, raw, ids, side**3)
        scale, _, gas, u, sums = gas_totals(raw, side, False)
        mass = dm[0, 0]
        require(a == value == scale and np.all(dm[:, 0] == mass) and not np.any(gas[:, 8:10]),
                "frame values")
        members = reference(side, mass)
        steps, retries = struct.unpack_from("<2d", raw, 8)
        require(steps.is_integer() and retries.is_integer(), "step counters")
        frame = dict(state=digest(raw), ids=digest(ids), a=a, steps=int(steps),
                     repeated=int(retries), permuted=int(np.sum(sequence != np.arange(side**3))))
        phase = digest(dm[:, 1:].astype("<f8").tobytes())
        if expected:
            require(all(expected["frames"][k][key] == v for key, v in frame.items()), "frame hashes")
            if a == .4:
                require(phase == expected["end"]["uncompressed"], "phase hash")
        if a == epochs[-1]:
            require(raw == (box/"restart.bin").read_bytes() and
                    ids == (box/"restart.bin.ids").read_bytes(), "restart bytes")
        energy = ledger(dict(history=history, restart_equal=True), sums, first, frame)
        detail = regions(gas, u, a, dm[members, 1:4], side)
        require(detail["signed_work"] == sums["work"] and detail["sums"]["heat"] == sums["heat"],
                "energy checks")
        buckets = detail["sums"]
        total = fsum([buckets["heat"], buckets["positive"], -buckets["negative"],
                      sums["kinetic_gas"], sums["kinetic_dark"], sums["released"]])
        error = (total-first["sums"]["ledger"])/sums["kinetic"]
        require(abs(error-energy["signed_open_over_k"]) < 1e-10, "independent balance")
        frames.append(dict(frame, phase=phase, energy=energy, sums=sums, regions=detail))
    return dict(side=side, origin=first["origin"], history=history, frames=frames,
                passes=all(f["energy"]["passes"] for f in frames))


if __name__ == "__main__":
    donor = Path("donor")
    trajectory = read(donor/"result.json")
    result = check(donor, trajectory["plan"]["side"], trajectory)
    raw = (json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(raw)
    print("Verified", digest(raw))
