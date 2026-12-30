"""One early native state, its actual opening energy, and signed work around 007 IDs."""
import json
from hashlib import sha256
from math import fsum
from pathlib import Path
import struct
import sys

import numpy as np

from cosmic_groups import require
from fields import regions
from lineage import INITIAL, permutation, unpack
from measure import ORIGINS
from opening import TARGETS, digest, gas_totals, read


def locations(side, frame, dark, raw):
    n = side**3
    companion = Path("state.ids").read_bytes()
    require(len(companion) == 112+4*n and digest(companion) == frame["ids"]
            and companion[:16] == struct.pack("<8sQ", b"DXID0001", n)
            and companion[16:48].hex() == ORIGINS[side]
            and companion[48:80].hex() == digest(raw) == frame["state"]
            and sha256(companion[:-32]).digest() == companion[-32:], "identity binding")
    sequence = permutation(np.frombuffer(companion, "<u4", n, 80), n)
    ordered = dark[sequence]
    require(digest(ordered[:, 1:].astype("<f8").tobytes()) == frame["uncompressed"]
            and np.count_nonzero(sequence != np.arange(n)) == frame["rows_moved"]
            and (ordered[:, 0] == frame["particle_mass"]).all(), "dark phase")
    view, matched = read("view.json"), read("target.json")
    require(view["index"] == matched["index"] == 7 and view["side"] == side
            and view["particle_mass"] == frame["particle_mass"] and matched["qualifies"],
            "reference sample")
    high = matched["selections"]["100"]
    require(high["same"] and high["strict_cuts"] == [100, 801], "changing cuts")
    pair, = high["nominal"]["pairs"]
    which = "coarse" if side == 32 else "fine"
    leader = pair[which+"_id"]
    members = unpack(view["mapping"], "view.gz") == leader-n-1
    count = int(members.sum())
    require((leader, count) == {32: (33207, 121), 64: (265623, 939)}[side]
            and pair[which+"_count"] == count, "cohort membership")
    return ordered[members, 1:4], dict(leader=leader, members=count)


def ledger(run, state, first, frame):
    rows = [list(map(float, s.split())) for s in run["history"]]
    row, = [r for r in rows if r[1] == frame["steps"]]
    require(row[0] == round(frame["a"], 6) and row[2] == frame["repeated"], "printed time")
    base = rows[0]
    printed = {k: abs(row[i]/state[k]-1) for i, k in
               [(3, "heat"), (4, "work"), (5, "kinetic"), (7, "released"), (8, "gas_mass")]}
    require(max(printed.values()) <= 1e-8, "history or binary energy mismatch")
    initial = first["sums"]
    balance = state["ledger"]-initial["ledger"]
    k = state["kinetic"]
    early = fsum(base[i] for i in [3, 4, 5, 7])
    judge = abs(fsum(row[i] for i in [3, 4, 5, 7])-early)/row[5]
    checks = dict(opening_residual=abs(balance/k) <= .02, first_log_residual=judge <= .02,
                  gas_mass=abs(state["gas_mass"]/initial["gas_mass"]-1) <= 1e-10
                  and abs(row[8]/base[8]-1) <= 1e-10,
                  volume=abs(state["volume_error"]) <= 1e-9,
                  momentum=max(state["momentum"], row[9]) <= 1e-6,
                  no_retries=frame["repeated"] == 0, restart=run["restart_equal"])
    return dict(first_logged_a=base[0], first_logged_step=int(base[1]),
                initial_ledger=initial["ledger"], first_log_ledger=early,
                energy_differences=printed, judge_open_over_k=judge,
                signed_open_over_k=balance/k, signed_open_over_u=balance/state["heat"],
                dropping_work_over_k=(balance-state["work"]+initial["work"])/k,
                signed_work_over_k=state["work"]/k, mass_change=state["gas_mass"]/initial["gas_mass"]-1,
                checks=checks, passes=all(checks.values()))


def audit(side, k):
    first, run = read("initial.json"), read("native.json")
    require(first["side"] == run["side"] == side and first["a"] == INITIAL
            and first["origin"] == run["opening_digest"] == ORIGINS[side], "opening match")
    frame = run["frames"][str(k)]
    raw = Path("state.bin").read_bytes()
    a, dark, gas, u, sums = gas_totals(raw, side, False)
    steps, repeated = struct.unpack_from("<2d", raw, 8)
    require(a == frame["a"] == TARGETS[k] and steps == frame["steps"]
            and repeated == frame["repeated"] and not np.any(gas[:, 8:10]), "snapshot")
    cohort, source = locations(side, frame, dark, raw)
    detail = regions(gas, u, a, cohort, side)
    require(detail["signed_work"] == sums["work"] and detail["sums"]["heat"] == sums["heat"],
            "cross-sums")
    return dict(a=a, side=side, index=k, cohort=source, sums=sums, regions=detail,
                energy=ledger(run, sums, first, frame))


if __name__ == "__main__":
    print(json.dumps(audit(*map(int, sys.argv[1:])), indent=2, allow_nan=False))
