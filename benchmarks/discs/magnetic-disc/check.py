#!/usr/bin/env python3
"""Replay the controls in PROTOCOL.md without numerical simulation packages."""
import math
from pathlib import Path
import re
import statistics
import sys

HEADER = ("time steps rho_min p_min pressure energy maxwell reynolds y_fraction bx by ux uy "
          "field_max magnetic phi_rms centred face face_rms mass px py pz total mean_error "
          "net_gravity gravity_balance potential gravity_work background shear cooled seam orbit")
LINEAR = [("channel", 8), ("channel", 16), ("channel", 32),
          ("boost", 16), ("half", 16), ("stable", 32)]
PILOTS = [("turbulent", n, seed) for n in (12, 16) for seed in (11, 29)]
PILOTS.append(("hydro", 12, 11))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path, case, n, seed, start, end, allow_stop=False):
    lines = path.read_text().splitlines()
    require(lines[:2] == [f"RUN {case} {n} {seed} {start*4} {end}", "COLUMNS " + HEADER],
            f"wrong header {path}")
    rows = []
    steps = -1
    tick = 4 * start
    states = []
    for line in lines[2:-1]:
        fields = line.split()
        require(bool(fields), "empty line")
        if fields[0] == "ROW":
            require(len(fields) == len(HEADER.split()) + 1, "wrong measurement length")
            row = dict(zip(HEADER.split(), map(float, fields[1:])))
            require(all(map(math.isfinite, row.values())), "nonfinite measurement")
            require(row["time"] == tick/4 and int(fields[2]) > steps, "time or step mismatch")
            require(tick != 0 or int(fields[2]) == 0, "missing initial state")
            require(row["pressure"] >= row["p_min"] and row["face"] >= row["face_rms"] *
                    math.sqrt(max(0, 2 * row["magnetic"])) - 1e-11, "inconsistent extrema")
            require(all(row[k] >= 0 for k in ("energy", "magnetic", "phi_rms", "centred",
                                             "face", "face_rms", "mean_error", "net_gravity", "cooled")),
                    "negative norm or energy")
            require(0 <= row["y_fraction"] <= 1 and row["pressure"] > 0, "invalid fraction or pressure")
            if case == "hydro":
                require(all(row[k] == 0 for k in ("magnetic", "field_max", "energy", "maxwell")),
                        "magnetized control")
            rows.append(row)
            steps = int(fields[2])
            tick += 1
        elif fields[0] == "STATE":
            require(len(fields) == 4 and int(fields[1]) == tick - 1 and
                    int(fields[2]) == steps and re.fullmatch("[0-9a-f]{64}", fields[3]), "invalid digest")
            states.append(tick - 1)
        else:
            raise ValueError(f"unexpected record in {path}")
    expected = [k for k in range(4*start + 1, tick) if k % 8 == 0 or k == 4*end]
    require(rows and states == expected, f"missing or repeated checkpoint in {path}")
    if allow_stop and lines[-1].startswith('Error: "step '):
        error = re.fullmatch(r'Error: "step (\d+), t=([^ ]+) dt=([^:]+): (.+)"', lines[-1])
        require(error and int(error[1]) >= steps, "invalid stop record")
        t, dt = map(float, error.group(2, 3))
        require((tick-1)/4 <= t < tick/4 and t < end and math.isfinite(dt) and dt > 0,
                "inconsistent stop time")
        return rows, t
    require(tick == 4*end + 1 and lines[-1] == f"COMPLETE {end} {steps}",
            f"incomplete case {path}")
    return rows, None


def limits(rows):
    budget = max(abs(row[k]) for k in ("mass", "px", "py", "pz", "total") for row in rows)
    centred = max(row["centred"] for row in rows)
    mean = max(row["mean_error"] for row in rows)
    positive = min(min(row["rho_min"], row["p_min"]) for row in rows) > 0
    return positive and budget < 1e-9 and centred < 1e-10 and mean < 1e-10


def reference(stable):
    w = math.sqrt(15/16)
    if not stable:
        return [v * math.exp(1.5) * 1e-5 for v in (1, 1, w/0.75, -w/0.75)]
    # Stable mode, integrated in amplitude space with independent RK4.
    def rhs(v):
        x, y, a, b = v
        return [2*y - 2*w*a, -0.5*x - 2*w*b, 2*w*x, 2*w*y - 1.5*a]

    v, dt = [1e-5, 0, 0, 0], 2/4096
    for _ in range(4096):
        a = rhs(v)
        b = rhs([x + dt*y/2 for x, y in zip(v, a)])
        c = rhs([x + dt*y/2 for x, y in zip(v, b)])
        d = rhs([x + dt*y for x, y in zip(v, c)])
        v = [x + dt*(j+2*k+2*l+m)/6 for x, j, k, l, m in zip(v, a, b, c, d)]
    return v


def growth(folder):
    rates, errors, checks = {}, [], []
    print("| Case | N | Growth / Ω | Relative mode error | Max face diagnostic |")
    print("| --- | ---: | ---: | ---: | ---: |")
    for case, n in LINEAR:
        key = case + str(n)
        rows, _ = read(folder / (key + ".txt"), case, n, 0, 0, 2)
        checks.append(limits(rows))
        first, last = rows[0], rows[-1]
        def velocity(row):
            return math.hypot(row["ux"], row["uy"])

        require(abs(first["ux"] - 1e-5) < 1e-13, "wrong initial radial velocity")
        rates[key] = math.log(velocity(last) / velocity(first))/2
        expected = reference(case == "stable")
        actual = [last[k] for k in ("ux", "uy", "bx", "by")]
        error = math.dist(actual, expected) / math.hypot(*expected)
        if case == "channel":
            errors.append(error)
        if case == "stable":
            checks.append(error < 0.1)
        rate = "—" if case == "stable" else f"{rates[key]:.7f}"
        face = max(row["face"] for row in rows)
        print(f"| {case} | {n} | {rate} | {error:.6g} | {face:.3g} |")
    a, b, c = errors
    require(min(a, b, c) > 0, "undefined order")
    order = math.log2(a/c)/2
    checks.extend([abs(rates["channel32"]/0.75-1) <= 0.01,
                   a > b > c, order >= 1.7, c < 0.03])
    half = abs(rates["channel16"] - rates["half16"])
    boost = abs(rates["channel16"] - rates["boost16"])
    checks.extend([half < 0.002, boost < 1e-9])
    print()
    print(f"Order {order:.3f}. Rate changes with half steps {half:.3g} and boost {boost:.3g}.")
    return all(checks)


def pilots(folder):
    samples = {}
    print("| Case | N | Seed | End or stop Ωt | Last sample | Min density | Min pressure | Last E | Last y fraction |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for case, n, seed in PILOTS:
        key = ("m" if case == "turbulent" else "h") + f"{n}s{seed}"
        rows, stop = read(folder / (key + ".txt"), case, n, seed, 0, 10, True)
        label = "10 complete" if stop is None else f"{stop:.5f} stopped"
        last = rows[-1]
        rho = min(r["rho_min"] for r in rows)
        p = min(r["p_min"] for r in rows)
        print(f"| {case} | {n} | {seed} | {label} | {last['time']:.2f} | {rho:.3g} | {p:.3g} | "
              f"{last['energy']:.5g} | {last['y_fraction']:.3g} |")
        if stop is None and limits(rows):
            samples[key] = rows
    return samples


def stats(part):
    def avg(key):
        return statistics.fmean(r[key] for r in part)

    stress = avg("maxwell") + avg("reynolds")
    return (avg("energy"), avg("maxwell"), stress, avg("y_fraction"),
            stress / avg("pressure"))


def window(rows, report=False):
    require([r["time"] for r in rows] == [i/4 for i in range(241)], "missing time in full history")
    win = rows[81:]
    initial = rows[0]["energy"]
    require(initial > 0, "missing magnetic perturbation")
    peak = max(rows[:80], key=lambda r: r["energy"])
    face = max(r["face_rms"] for r in win)
    checks = {"budgets, mean field, centred divergence and positivity": limits(rows),
              "growth before window": peak["energy"] > 20*initial,
              "RMS face divergence": face < 0.1}
    blocks = [stats(win[i:i+40]) for i in range(0, 160, 40)]
    for i, (energy, maxwell, stress, fraction, _) in enumerate(blocks, 1):
        checks[f"block {i} energy"] = energy > 10*initial
        checks[f"block {i} Maxwell stress"] = maxwell > 0
        checks[f"block {i} total stress"] = stress > 0
        checks[f"block {i} variation in y"] = fraction >= 0.1
    first, second = stats(win[:80]), stats(win[80:])
    if report:
        print(f"Peak E / initial E {peak['energy']/initial:.6g} at {peak['time']:.2f}")
        print(f"Maximum relative RMS face diagnostic in window {face:.6g}")
    for k, label in enumerate(("E", "Maxwell")):
        value = second[k] / first[k] if first[k] > 0 else None
        checks[f"half-window ratio for {label}"] = value is not None and 0.5 <= value <= 2
        if report:
            print(f"Late / early {label}", "undefined" if value is None else f"{value:.6g}")
    if report:
        print("Run checks", "pass" if all(checks.values()) else "FAIL")
        for key, passed in checks.items():
            if not passed:
                print("Failed", key)
    return all(checks.values()), stats(win), blocks


def compare(summaries, control):
    """Test the signed stress of each seed before using the smaller one as a reference."""
    bound = 0.2 * min(summaries[12, s][2] for s in (11, 29))
    checks = [abs(control) < bound]
    print(f"Absolute control stress {abs(control):.6g} against {bound:.6g}",
          "pass" if checks[-1] else "FAIL")
    for i, name in [(0, "energy"), (4, "stress / pressure")]:
        low, high = [statistics.fmean(summaries[n, s][i] for s in (11, 29)) for n in (12, 16)]
        if low <= 0:
            print(f"Fine / coarse {name} undefined")
            checks.append(False)
            continue
        checks.append(0.5 <= high / low <= 2)
        print(f"Fine / coarse {name} {high / low:.6g} ({high:.6g} / {low:.6g})",
              "pass" if checks[-1] else "FAIL")
    return all(checks)


def saturation(folder, inputs):
    require(len(inputs) == len(PILOTS), "cannot evaluate without every pilot")
    checks, summaries = [], {}
    for case, n, seed in PILOTS:
        key = ("m" if case == "turbulent" else "h") + f"{n}s{seed}"
        extension, _ = read(folder / (key + ".txt"), case, n, seed, 10, 60)
        require(extension[0] == inputs[key][-1], "changed sample at restart")
        rows = inputs[key] + extension[1:]
        if case == "hydro":
            checks.append(limits(rows))
            stress = statistics.fmean(row["reynolds"] for row in rows[81:])
            print(f"Hydrodynamic stress {stress:.6g}, control checks", "pass" if checks[-1] else "FAIL")
            continue
        print(key)
        ok, summary, blocks = window(rows, report=True)
        checks.append(ok)
        summaries[n, seed] = summary
        print("Interval    E    Maxwell    total stress    y fraction    stress / pressure")
        for i, block in enumerate(blocks):
            print(f"block {i+1}", *(f"{v:.6g}" for v in block))
        print("mean", *(f"{v:.6g}" for v in summary))
        print("block standard deviation", *(f"{statistics.stdev(v):.6g}" for v in zip(*blocks)))
    checks.append(compare(summaries, stress))
    return all(checks)


def main(argv):
    if len(argv) == 1:
        ok = growth(Path(argv[0]))
        print("Linear controls " + ("pass." if ok else "FAIL."))
    elif len(argv) == 2 and argv[0] in ("pilots", "saturation"):
        root = Path(argv[1])
        inputs = pilots(root / "pilots")
        ok = len(inputs) == len(PILOTS)
        if not ok:
            print("Short runs incomplete or failed. No saturation verdict.")
        elif argv[0] == "pilots":
            print("Short runs pass. No saturation verdict.")
        else:
            ok = saturation(root / "extensions", inputs)
            print("Saturation checks " + ("pass." if ok else "FAIL."))
    else:
        raise ValueError("use check.py LINEAR_FOLDER or check.py pilots|saturation ROOT")
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, OSError, IndexError, ZeroDivisionError, OverflowError) as err:
        print(f"Invalid evidence: {err}", file=sys.stderr)
        sys.exit(2)
