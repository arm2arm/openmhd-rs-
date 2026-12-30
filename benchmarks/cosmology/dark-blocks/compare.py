"""Reduce independently produced endpoints on REANA. See PROTOCOL.md."""

import json
import math
from pathlib import Path
import re
import struct

from run import CASES, COUNT, END, WIDTH, digest, fixture


def require(good, label):
    if not good:
        raise ValueError(label)


def decode(raw):
    require(len(raw) == 8 * (6 + 23 * COUNT), "snapshot size")
    header = struct.unpack_from("<6d", raw)
    require(header[4:] == (COUNT, COUNT), "species counts")
    require(all(math.isfinite(x) for (x,) in struct.iter_unpack("<d", raw)), "finite state")
    first = 8 * (6 + 16 * COUNT)
    gas = list(struct.iter_unpack("<16d", raw[48:first]))
    dark = list(struct.iter_unpack("<7d", raw[first:]))
    require(all(c[3] > 0 and c[15] > 0 for c in gas), "gas mass and volume")
    require(all(p[0] > 0 for p in dark), "dark mass")
    return header, gas, dark


def budget(gas, dark):
    gas_mass = math.fsum(q[3] for q in gas)
    dark_mass = math.fsum(q[0] for q in dark)
    momenta = [q[4:7] for q in gas] + [tuple(p[0] * u for u in p[4:]) for p in dark]
    momentum = [math.fsum(axis) for axis in zip(*momenta)]
    size = math.fsum(math.hypot(*p) for p in momenta)
    return gas_mass, dark_mass, momentum, size


def conservation(state, initial):
    _, gas, dark = state
    gas_mass, dark_mass, momentum, size = budget(gas, dark)
    gas0, dark0, p0, _ = initial
    heat = min(q[7] - 0.5 * math.hypot(*q[4:7]) ** 2 / q[3] for q in gas)
    return {
        "gas_mass_relative": abs(gas_mass / gas0 - 1),
        "dark_mass_relative": abs(dark_mass / dark0 - 1),
        "momentum_relative": math.dist(momentum, p0) / size,
        "least_thermal": heat,
    }


def errors(state, reference):
    _, gas, dark = state
    _, gas_ref, dark_ref = reference

    def rms(rows, target, cols, periodic=False):
        def difference(a, b):
            d = a - b
            return math.remainder(d, WIDTH) if periodic else d

        return math.sqrt(
            math.fsum(difference(a[k], b[k]) ** 2 for a, b in zip(rows, target) for k in cols)
            / COUNT
        )

    return {
        "dark_position": rms(dark, dark_ref, range(1, 4), True),
        "dark_velocity": rms(dark, dark_ref, range(4, 7)),
        "gas_mass": rms(gas, gas_ref, [3]),
        "gas_momentum": rms(gas, gas_ref, range(4, 7)),
    }


def clocks(case):
    lines = Path(case + ".txt").read_text().splitlines()
    result = []
    for line in lines:
        if not line:
            continue
        match = re.fullmatch(
            r"dark-blocks step=(\d+) a=(\S+) bins=(\[.*\]) kicks=(\[.*\]) drifts=(\d+)", line
        )
        require(match, "clock report")
        step, epoch, populations, kicks, drifts = match.groups()
        populations, kicks = map(json.loads, (populations, kicks))
        require(sum(populations) == COUNT and len(populations) == len(kicks), "clock totals")
        require(int(drifts) == 1 << (len(populations) - 1), "dyadic drifts")
        result.append(dict(step=int(step), a=float(epoch), bins=populations, kicks=kicks,
                           drifts=int(drifts)))
    return result


def compare():
    raw = {case: Path(case + ".bin").read_bytes() for case in CASES if case != "mismatch"}
    states = {c: decode(v) for c, v in raw.items()}
    reports = {c: clocks(c) for c in raw}
    start = fixture()
    initial = budget(*decode(start)[1:])
    totals = {c: conservation(s, initial) for c, s in states.items()}
    rms = {c: errors(states[c], states["fine"]) for c in ("shared", "active", "half")}
    tests = {
        "epochs": all(s[0][0] == END for s in states.values()),
        "step_counts": all(s[0][1] == {"half": 4, "fine": 32}.get(c, 2)
                           for c, s in states.items()),
        "same_coarse": raw["coarse"] == raw["shared"],
        "same_ranks": raw["active"] == raw["mpi"] == raw["resume"],
        "same_clocks": (reports["active"] == reports["mpi"]
                        and reports["resume"] == reports["active"][1:]),
        "multi_level": (len(reports["active"]) == 2 and
                        all(sum(n > 0 for n in r["bins"]) >= 2 and sum(r["kicks"][1:]) > 0
                            for r in reports["active"])),
        "changed_trajectory": raw["active"] != raw["shared"],
        "conservation": all(max(b["gas_mass_relative"], b["dark_mass_relative"]) < 1e-11
                            and b["momentum_relative"] < 1e-9 and b["least_thermal"] > 0
                            for b in totals.values()),
        "velocity_decreases": rms["half"]["dark_velocity"] < rms["active"]["dark_velocity"],
        "momentum_decreases": rms["half"]["gas_momentum"] < rms["active"]["gas_momentum"],
    }
    result = {
        "tests": tests,
        "start_sha256": digest(start),
        "end_sha256": {c: digest(v) for c, v in raw.items()},
        "rms": rms,
        "conservation": totals,
        "clocks": {c: reports[c] for c in ("active", "half", "coarse")},
    }
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False), flush=True)
    require(all(tests.values()), "see individual limits")


if __name__ == "__main__":
    compare()
