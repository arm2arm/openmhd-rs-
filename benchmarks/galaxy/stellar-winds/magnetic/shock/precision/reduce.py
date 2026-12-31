"""Measure concentration of error without mixing guard stops or field strengths."""
import argparse
import ast
import csv
import math
import re
from typing import NamedTuple

from cases import HERE, SIZES, WATCH, receipts
from convergence import numbers, require

TIMES = (0.0, 0.125, 0.30, 0.45, 0.60)
WINDOWS = ("primary", "core", "shoulder", "outer")
METRICS = ("rho", "p", "Bz", "Bz_per_mass", "entropy", "normal_flux", "v_transverse")
RETURN = ("magnetic_stress", "gas_pressure", "incident_speed")


class Moments(NamedTuple):
    bias: float
    mae: float
    rms: float


class State(NamedTuple):
    time: float
    steps: int
    retries: int
    mass: float
    momentum: float
    energy: float
    rho_min: float
    p_min: float
    fit: float
    face: float
    ratio: float
    failed: int
    linear: int
    zones: dict


class Run(NamedTuple):
    gas: str
    energy0: float
    snapshots: list
    stop: object


def unpack(row, name):
    marker, label, volume, *values = row.split()
    names = RETURN if name == "return" else METRICS
    require((marker, label, len(values)) == ("REGION", name, 3 * len(names)), name)
    v, *data = numbers([volume, *values])
    require(v > 0, name + " volume")
    result = {}
    for i, key in enumerate(names):
        m = Moments(*data[3*i:3*i+3])
        require(abs(m.bias) <= m.mae+1e-12 and 0 <= m.mae <= m.rms+1e-12, name + " " + key)
        result[key] = m
    return v, result


def union(zones):
    (v, main), (x, inner), (y, side) = (zones[key] for key in WINDOWS[:3])
    require(abs(v-x-y) <= 1e-12*v, "union volume")
    for key in METRICS:
        for i in range(3):
            power = 2 if i == 2 else 1
            combined = (x*inner[key][i]**power + y*side[key][i]**power)/v
            require(abs(main[key][i]**power - combined) <= 1e-12, "union " + key)


def parse(text, label, field):
    lines = text.split(" ... START ")[1].splitlines()
    mode, n, nx, length, b, mass, energy, gas = lines.pop(0).split()
    n = int(n)
    width = 9 if mode == "wide" else 6
    require(f"{mode}-{n}" == label and int(nx) == width*n//6 and float(length) == width, label)
    require(float(b) == field and re.fullmatch("[0-9a-f]{64}", gas), label + " identity")
    require(math.isclose(float(mass), width*(48/n)**2, rel_tol=1e-10), label + " mass")
    require(math.isfinite(float(energy)) and float(energy) > 0, label + " energy")
    states = []
    while lines and lines[0].startswith("STATE "):
        _, *words = lines.pop(0).split()
        require(len(words) == 13 and len(states) < len(TIMES), label + " state")
        tick = TIMES[len(states)]
        zones = {"return": unpack(lines.pop(0), "return")}
        if tick >= 0.3:
            zones.update({name: unpack(lines.pop(0), name) for name in WINDOWS})
            union(zones)
        state = State(float(words[0]), int(words[1]), int(words[2]), *numbers(words[3:11]),
                      int(words[11]), int(words[12]), zones)
        require(tick <= state.time <= min(tick+0.05, 0.6), label + " time")
        if states:
            require(state.steps > states[-1].steps and state.retries >= states[-1].retries,
                    label + " clock")
        else:
            require(state.time == 0 and state.steps == 0, label + " start")
        require(state.failed == 0 and min(state.rho_min, state.p_min) > 0, label + " physical")
        require(min(state.fit, state.face, state.ratio, state.momentum) >= 0, label + " norms")
        states.append(state)
    require(states and lines, label + " state inventory")
    stop = None
    if lines[0].startswith("STOP "):
        _, t, step, reason = lines[0].split(maxsplit=3)
        require(states[-1].time <= float(t) < 0.6 and int(step) >= states[-1].steps, label + " stop")
        require(reason == WATCH, label + " reason")
        stop = float(t)
    else:
        require(lines[0] == "ok" and len(states) == len(TIMES), label + " endpoint")
        end = states[-1]
        require(max(abs(end.mass), end.momentum, abs(end.energy)) <= 1e-10, label + " budgets")
    return Run(gas, float(energy), states, stop)


def load():
    packets = receipts()
    controls = packets.pop("controls")
    require(controls["balance"].count("BALANCE ") == 2, "both fields")
    rows = {}
    for group, records in packets.items():
        field = 0.8 if group == "standard" else 0.4
        for label, text in records.items():
            mode, n = label.split("-")
            rows[field, mode, int(n)] = parse(text, label, field)
        for n in SIZES:
            a, b = rows[field, "abrupt", n], rows[field, "turn", n]
            require(a.gas == b.gas, f"unmatched gas at {n}")
    standard = rows[0.8, "abrupt", 96]
    if standard.stop is None:
        previous = (HERE.parent / "integration/rows/damped.txt").read_text()
        reference = ast.literal_eval(re.search(r"shock damped (\[.*?\])", previous)[1])
        values = standard.snapshots[-1].zones["primary"][1]
        for k, expected in zip(METRICS[:3], reference):
            got = values[k].bias
            require(abs(got) < 0.05 and abs(got-expected) <= 5e-5, "N96 " + k)
    return rows


def write_csv(rows, path):
    with path.open("w", newline="") as handle:
        out = csv.writer(handle)
        out.writerow(["field", "mode", "n", "stop", "target", *State._fields[:-1],
                      "zone", "volume", "quantity", *Moments._fields])
        for (b, mode, n), r in rows.items():
            for tick, s in zip(TIMES, r.snapshots):
                for zone, (volume, metrics) in s.zones.items():
                    for key, m in metrics.items():
                        out.writerow([b, mode, n, r.stop, tick, *s[:-1], zone, volume, key, *m])


def differences(rows, path):
    """Match target times, preserving the distinct actual step endpoints."""
    with path.open("w", newline="") as handle:
        out = csv.writer(handle)
        out.writerow(["field", "mode", "n", "target", "baseline_time", "time",
                      "zone", "quantity", "bias_delta", "mae_delta", "rms_delta"])
        for (b, mode, n), r in rows.items():
            if mode == "abrupt":
                continue
            baseline = rows[b, "abrupt", n]
            for tick, a, s in zip(TIMES, baseline.snapshots, r.snapshots):
                for zone, (_, metrics) in s.zones.items():
                    for key, m in metrics.items():
                        initial = a.zones[zone][1][key]
                        delta = [x-y for x, y in zip(m, initial)]
                        out.writerow([b, mode, n, tick, a.time, s.time, zone, key, *delta])


def report(rows):
    for (field, mode, n), r in rows.items():
        layer = [s.zones["return"][1] for s in r.snapshots]
        print(f"{field} {mode:6} {n} initial stress MAE {layer[0]['magnetic_stress'].mae:.5e}", end=" ")
        if len(layer) > 1:
            print(f"early p MAE {layer[1]['gas_pressure'].mae:.5e}", end=" ")
        if r.stop is not None:
            print("STOP at outer step starting", r.stop)
            continue
        endpoint = r.snapshots[-1].zones["primary"][1]
        print("p, Bz bias/MAE (%)", *(f"{100*endpoint[k].bias:+.5f}/{100*endpoint[k].mae:.5f}" for k in ("p","Bz")))
    for field in sorted({k[0] for k in rows}, reverse=True):
        for mode in ("abrupt", "turn", "wide"):
            ladder = [r for (b,m,_),r in sorted(rows.items()) if (b,m)==(field,mode)]
            if not ladder or any(r.stop is not None for r in ladder):
                continue
            for index in range(2):
                failing = []
                for key in METRICS:
                    values = [abs(r.snapshots[-1].zones["primary"][1][key][index]) for r in ladder]
                    if any(y >= x for x,y in zip(values, values[1:])):
                        failing.append(key)
                print(field, mode, Moments._fields[index], "nondecreasing steps in", failing)
            if mode != "abrupt":
                original = rows[field,"abrupt",192]
                if original.stop is None:
                    for k in ("p","Bz"):
                        delta = ladder[-1].snapshots[-1].zones["primary"][1][k].bias
                        delta -= original.snapshots[-1].zones["primary"][1][k].bias
                        print("N192", mode, k, f"{100*delta:+.5f} pp", "FLAG" if abs(delta)>=0.005 else "")
    snapshots = [s for r in rows.values() for s in r.snapshots]
    for name in ("mass","momentum","energy","fit","face","ratio","linear","failed","retries"):
        print("max |"+name+"|", max(abs(getattr(s,name)) for s in snapshots))
    for name in ("rho_min","p_min"):
        print(name,min(getattr(s,name) for s in snapshots))


if __name__ == "__main__":
    from pathlib import Path
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--csv", type=Path)
    p.add_argument("--differences", type=Path)
    args = p.parse_args()
    runs = load()
    report(runs)
    if args.csv:
        write_csv(runs, args.csv)
    if args.differences:
        differences(runs, args.differences)
