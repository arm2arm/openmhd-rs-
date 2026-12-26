"""Reduce ROW records and optionally verify the four downloaded checkpoints."""

import argparse
import hashlib
import json
import math
import struct
from pathlib import Path


CASES = {"full1": range(7), "full2": range(7), "prefix2": range(4), "resume3": range(3, 7)}
FIELDS = ("launched_kg", "credited", "pending", "spent", "expected_kg", "drawn_kg",
          "energy", "thermal_exchange", "floor", "mass", "metals", "momentum")
LIMIT = 1e-10
EPSILON = (0.1 / 0.9 * 1.380649e-23 * 1e8 * (2 * 0.76 + 0.75 * 0.24)
           / ((5 / 3 - 1) * 1.67262192595e-27))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def relative(delta, scale):
    return abs(delta / scale) if scale else (0.0 if delta == 0 else math.inf)


def rows(path, steps):
    found = {}
    for line in path.read_text().splitlines():
        if not line.startswith("ROW "):
            continue
        _, step, digest, events, *numbers, refused = line.split()
        step = int(step)
        values = [float(x) for x in numbers]
        require(len(values) == len(FIELDS) and all(map(math.isfinite, values)), "invalid row")
        require(len(bytes.fromhex(digest)) == 32 and step not in found, "invalid state digest or step")
        require(int(refused) == 0, f"{path.name} step {step} refused sources")
        found[step] = dict(zip(FIELDS, values), digest=digest, events=int(events))
    require(list(found) == list(steps), f"{path.name} incomplete steps")
    return found


def checkpoint(data, step, row):
    """Check the file seal, model and gas reservoirs independently of Rust."""
    digest = lambda b: hashlib.sha256(b).digest()
    require(digest(data).hex() == row["digest"] and digest(data[:-32]) == data[-32:], "checksum")
    require(data[:8] == b"galaxy07", "wrong schema")
    count = lambda i: struct.unpack_from("<Q", data, 8 * i)[0]
    value = lambda i: struct.unpack_from("<d", data, 8 * i)[0]
    n = count(41)
    require(count(22) == step and n == 13**3, "unexpected step or cell count")
    bodies = 42 + n * 13
    header = bodies + 1 + 11 * count(bodies)
    require((value(header), value(header + 1)) == (0.1, 1e4), "changed wind configuration")
    require(count(header + 8) == row["events"] and count(header + 12) == n, "wind counts")
    for offset, name in enumerate(("credited", "spent", "launched_kg"), 9):
        require(value(header + offset) == row[name], "wind ledger " + name)
    require(len(data) == 8 * (header + 13 + n) + 32, "wind file size")
    balances = struct.unpack_from(f"<{n}d", data, 8 * (header + 13))
    require(all(x >= 0 and math.isfinite(x) for x in balances), "bad local reserve")
    require(relative(math.fsum(balances) - row["pending"], row["pending"]) <= LIMIT, "pending sum")
    names = set()
    for i in range(42, bodies, 13):
        names.add(count(i))
        mass = value(i + 4)
        require(mass > 0 and 0 <= value(i + 9) <= mass, "gas mass or metal mass")
        kinetic = 0.5 * math.fsum(value(i + k)**2 for k in (6, 7, 8)) / mass
        require(value(i + 5) > kinetic, "gas thermal energy")
    require(len(names) == n, "duplicate gas ID")


def check(directory, raw):
    data = {}
    states = {}
    for case, steps in CASES.items():
        data[case] = rows(directory / f"{case}.txt", steps)
        if raw:
            states[case] = (raw / case / "outputs/state.bin").read_bytes()
            checkpoint(states[case], steps[-1], data[case][steps[-1]])
    if raw:
        require(states["full1"] == states["full2"] == states["resume3"], "different final bytes")
    ref = data["full1"]
    for case, history in data.items():
        for step, row in history.items():
            require(row == ref[step], f"{case} differs at step {step}")
    start = ref[0]
    require(start["events"] == 0 and start["credited"] == 0, "dirty opening budget")
    require(ref[3]["pending"] > 0 and ref[3]["spent"] > 0, "restart lacks carry or spending")
    require(ref[6]["events"] > ref[3]["events"] > 0, "no launches across restart")
    worst = {}
    for step, r in ref.items():
        prev = ref[max(0, step - 1)]
        require(0 <= r["events"] - prev["events"] <= 13**3 // 2, "event count")
        for key in ("launched_kg", "credited", "spent", "expected_kg", "drawn_kg"):
            require(r[key] >= prev[key] >= 0, "nonmonotone " + key)
        require(r["pending"] >= 0, "negative reservoir")
        residual = math.fsum([r["energy"], -start["energy"], -r["thermal_exchange"],
                              -r["floor"], -r["spent"]])
        errors = {
            "credit": relative(r["credited"] - 0.1 * EPSILON * r["expected_kg"], r["credited"]),
            "carry": relative(math.fsum([r["pending"], r["spent"], -r["credited"]]), r["credited"]),
            "cost": relative(r["spent"] - 0.1 * EPSILON * r["launched_kg"] / 1e4, r["spent"]),
            "total_energy": relative(residual, start["energy"]),
            "mass": relative(r["mass"] - start["mass"], start["mass"]),
            "metals": relative(r["metals"] - start["metals"], start["metals"]),
        }
        for key, error in errors.items():
            require(error <= LIMIT, f"{key} residual {error} at step {step}")
            worst[key] = max(error, worst.get(key, 0.0))
        if r["spent"]:
            key = "energy_relative_to_spent"
            worst[key] = max(relative(residual, r["spent"]), worst.get(key, 0.0))
    return dict(max_relative=worst, checkpoint=ref[3], final=ref[6], raw_checked=bool(raw))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=Path, default=Path(__file__).parent / "rows")
    parser.add_argument("--raw", type=Path, help="directory with CASE/outputs/state.bin")
    args = parser.parse_args()
    print(json.dumps(check(args.rows, args.raw), indent=2, allow_nan=False))
