"""Replay both kicks, the particle drift and the force/work budgets in box units."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parents[6] / "tests/reference"
DATA = REFERENCE / "m4_face_work/9119760381"
SOURCE = "911976038100ae0524bcbf0d54419aac14532ea4"
DRIVER = "31ddea927a0b9c968d20ca89e588866e42721f294f925f0b492d0c1d90c25393"
METHODS = ("cic", "direct", "tsc32", "tsc64")
LEVELS = (1, 2, 4)
H = 1/256
TOL = 1e-10


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def near(a, b, label, tol=TOL):
    require(len(a) == len(b) and all(abs(x-y) <= tol for x, y in zip(a, b)), label)


def numbers(row, size):
    values = list(map(float, row))
    require(len(values) == size and all(map(math.isfinite, values)), "invalid numeric row")
    return values


def dot(a, b):
    return math.fsum(x*y for x, y in zip(a, b))


def rms(vectors):
    return math.sqrt(math.fsum(dot(v, v) for v in vectors)/len(vectors))


def delta(a, b, periodic=False):
    d = [x-y for x, y in zip(a, b)]
    return [x-round(x) for x in d] if periodic else d


def kick(v, a, dt):
    return [x + 0.5*dt*g for x, g in zip(v, a)]


def work(m, v, a, dt):
    u = kick(v, a, dt)
    return 0.5*m*(dot(u, u)-dot(v, v))


def check_sample(gas, dm):
    # GAS = mass, momentum, energy, gravity, volume, pressure
    # PART = mass, position, momentum per unit mass, gravity, pair gravity
    require(all(g[0] > 0 and g[8] > 0 and g[9] > 0 for g in gas), "thermodynamics")
    near([math.fsum(g[8] for g in gas)], [1.], "gas volume")
    require(all(p[0] == 1/16 and all(0 <= x < 1 for x in p[1:4]) for p in dm), "particle data")
    for k in range(3):
        pair = math.fsum(p[0]*p[10+k] for p in dm)
        joint = math.fsum(p[0]*p[7+k] for p in dm) + math.fsum(g[0]*g[5+k] for g in gas)
        near([pair, joint], [0., 0.], "nonreciprocal forcing")


def totals(gas, dm):
    combined = [math.fsum(g[k] for g in gas) for k in range(5)]
    for p in dm:
        combined[0] += p[0]
        for k in range(3):
            combined[k+1] += p[0]*p[k+4]
        combined[4] += 0.5*p[0]*dot(p[4:7], p[4:7])
    return combined


def apply(gas, dm, dt):
    # Reconstruct the instantaneous closing or opening kicks independently.
    total = 0.
    updated = []
    for p in dm:
        v, a = p[4:7], p[7:10]
        total += work(p[0], v, a, dt)
        updated.append(p[:4] + kick(v, a, dt) + p[7:])
    fluid = []
    for g in gas:
        m, a = g[0], g[5:8]
        v = [x/m for x in g[1:4]]
        w = work(m, v, a, dt)
        total += w
        fluid.append([m] + [m*x for x in kick(v, a, dt)] + [g[4]+w] + g[5:])
    return fluid, updated, total


def replay(trace, method, refinement):
    require(method in METHODS and refinement in LEVELS, "invalid configuration")
    dt = H/refinement
    lines = trace.splitlines()
    require(lines.count("RESUME") == 1, "restart census")
    idx = lines.index("RESUME")
    # The entire second-half force trace and budget must repeat exactly.
    start = lines.index(next(line for line in lines if line.startswith(f"SAMPLE {refinement} 0 ")))
    end = lines.index(next(line for line in lines if line.startswith(f"ENDPOINT {2*refinement} ")))
    require(lines[start:end] == lines[idx+1:-1], "restarted trajectory")
    require(re.fullmatch("MATCH [0-9a-f]{64}", lines[-1]), "native restart match")
    rows = iter(lines[:idx])

    def take(name):
        row = next(rows, "").split()
        require(row and row[0] == name, "expected "+name)
        return row[1:]

    def block(name, count, size):
        out = []
        for i in range(count):
            row = take(name)
            require(row[0] == str(i), "permanent order")
            out.append(numbers(row[1:], size))
        return out

    def endpoint(i):
        t, stamp, *rest = numbers(take("ENDPOINT"), 10)
        require(t == i and stamp == i*dt and min(rest[5:]) >= 0, "endpoint")
        return dict(total=rest[:5], div=rest[5:], state=block("STATE", 64, 6))

    def sample(i, call):
        t, c, stamp, pair_u, total_u = numbers(take("SAMPLE"), 5)
        require((t, c, stamp) == (i, call, (i+call)*dt), "force clock")
        dm, gas = block("PART", 64, 13), block("GAS", 27, 10)
        check_sample(gas, dm)
        return gas, dm, pair_u, total_u

    header = take("LIVE")
    require(header[:2] == [method, str(refinement)] and numbers(header[2:], 1) == [dt], "method or step")
    frames = [endpoint(0)]
    histories, defects, energies = [], [], []
    minimum = [math.inf, math.inf]
    worst = 0.
    contact = int((.375 + 1/2048)*refinement)
    last = None
    for i in range(2*refinement):
        gas, dm, pair_u, total_u = sample(i, 0)
        before = totals(gas, dm)
        if i == 0:
            initial = dm
            initial_gas = gas
            near(before, frames[0]["total"], "initial state")
            for p, q in zip(dm, frames[0]["state"]):
                near(p[1:7], q, "initial particles")
            initial_energy = before[4]+total_u
        else:
            prev_gas, prev_dm, prev_u, prev_total = last
            for p, q in zip(dm, prev_dm):
                near(p, q, "particle continuity")
            for a, b in zip(gas, prev_gas):
                near(a, b, "gas continuity")
            near([pair_u, total_u], [prev_u, prev_total], "potential continuity")
        if i == contact:
            for depth in (8, 9, 10):
                h = numbers(take("HISTORY"), 9)
                level, steps, births, deaths, mixed, deferred, commits, budget, gcl = h
                require(level == depth and births == deaths == 20 and steps >= 2**depth
                        and 0 < deferred <= births+deaths and mixed > 0
                        and 0 < commits < 27*steps and all(v.is_integer() for v in h[:7])
                        and 0 <= budget <= TOL and 0 <= gcl <= 1e-12, "contact audit")
                histories.append(h)
        gas1, dm1, end_u, end_total = sample(i, 1)
        for g in gas+gas1:
            minimum = [min(minimum[0], g[0]/g[8]), min(minimum[1], g[9])]
        opened, drifting, w0 = apply(gas, dm, dt)
        near(totals(opened, drifting), totals(gas1, dm1), "hydro conservation")
        pair_work = 0.
        for p, q in zip(drifting, dm1):
            near(p[4:7], q[4:7], "half kick")
            dx = delta(q[1:4], p[1:4], True)
            near(dx, [x*dt for x in p[4:7]], "drift")
            pair_work += 0.5*p[0]*dot(dx, [x+y for x, y in zip(p[10:], q[10:])])
        defects.append(end_u-pair_u+pair_work)
        closed, final, w1 = apply(gas1, dm1, dt)
        after = totals(closed, final)
        last = closed, final, end_u, end_total
        row = take("WINDOW")
        index, calls, reviews, a, b, applied = numbers(row[:6], 6)
        require((index, calls, reviews) == (i, 2, int(i == contact)), "event window")
        peaks = [max(abs(v) for g in group for v in g[5:8]) for group in (gas, gas1)]
        near([a, b, applied], peaks+[w0+w1], "recorded kick work")
        residual = numbers(json.loads(" ".join(row[6:])), 5)
        expected = delta(after, before)
        expected[4] -= applied
        near(residual, expected, "window budget")
        worst = max(worst, *map(abs, expected), *map(abs, residual))
        require(worst <= TOL, "conservation")
        energies.append(end_total-total_u+applied)
        if (i+1) % refinement == 0:
            frame = endpoint(i+1)
            near(frame["total"], after, "endpoint totals")
            for p, q in zip(final, frame["state"]):
                near(p[1:7], q, "endpoint particles")
            frames.append(frame)
    require(next(rows, None) is None and len(histories) == 3, "record count")
    net = frames[-1]["total"][4]+end_total-initial_energy
    near([net], [math.fsum(energies)], "energy accounting")
    return dict(method=method, refinement=refinement, frames=frames, initial=initial,
                initial_gas=initial_gas, histories=histories, minimum=minimum, worst=worst,
                defects=defects, pair_signed=math.fsum(defects), pair_absolute=math.fsum(map(abs, defects)),
                energy=net, relative_energy=net/initial_energy, restart=lines[-1].split()[1])


def compare_states(first, second):
    a, b = first["frames"][-1]["state"], second["frames"][-1]["state"]
    return dict(position=rms([delta(p[:3], q[:3], True) for p, q in zip(a, b)]),
                momentum=rms([delta(p[3:], q[3:]) for p, q in zip(a, b)]))


def old_contact(path):
    data = path.read_bytes()
    require(sha(data) == "e636a67111a1306eec7fda0be994740a0c6536b60343697abf4330f85851caa6",
            "contact source")
    trace = json.loads(gzip.decompress(data))["slurm"]["volume"]
    states = []
    for line in trace.splitlines():
        if line.startswith("FRAME "):
            states.append([])
        elif line.startswith("DM ") and len(line.split()[1]) == 32:
            states[-1].append(numbers(line.split()[3:9], 6))
    require(list(map(len, states)) == [64]*3, "previous contact census")
    return states


def compare_level(rows, reference=REFERENCE):
    require(set(rows) == set(METHODS), "missing method")
    direct = rows["direct"]
    n = direct["refinement"]
    old = old_contact(reference/"m4_volume_cic/4fe11a1392/traces.json.gz")
    raw = (reference/"m4_face_work/4ccf1cf756/cases.json.gz").read_bytes()
    require(sha(raw) == "374f60a3b827307850dfbf2bd7b422e259ed107887ab3baf5674203b16030286",
            "frozen force source")
    frozen = json.loads(gzip.decompress(raw))
    result = {}
    for method, row in rows.items():
        require((row["method"], row["refinement"]) == (method, n), "inconsistent run identity")
        for a, b in zip(row["initial_gas"], direct["initial_gas"]):
            near(a, b, "gas changed at startup", 1e-13)
        for a, b, original in zip(row["initial"], direct["initial"], old[0]):
            near(a[:7], b[:7], "different initial particles", 1e-13)
            near(a[1:7], original, "different particle fixture", 1e-13)
            near(delta(a[7:10], a[10:]), delta(b[7:10], b[10:]), "gas-particle change")
        if method == "cic" and n == 1:
            for frame, expected in zip(row["frames"], old):
                for a, b in zip(frame["state"], expected):
                    near(a, b, "prior CIC trajectory", 1e-12)
        force_error = rms([delta(p[10:], q[10:]) for p, q in zip(row["initial"], direct["initial"])])
        force_error /= rms([q[10:] for q in direct["initial"]])
        grid = method[3:] if method.startswith("tsc") else "8"
        key = {"direct": "point", "cic": "cic"}.get(method, "tree_tsc")
        previous = frozen[grid+"-volume"]["platforms"]["slurm"]["methods"][key]
        near([force_error], [previous["relative_rms"][0]], "frozen force discrepancy", 1e-12)
        result[method] = dict(**compare_states(row, direct), force_error=force_error,
                              **{k: row[k] for k in ("defects", "pair_signed", "pair_absolute",
                                  "energy", "relative_energy", "minimum", "worst", "histories", "restart")},
                              divergence=[f["div"] for f in row["frames"]])
    return result


def level(traces, refinement, reference=REFERENCE):
    require(set(traces) == set(METHODS), "incomplete force comparison")
    rows = {name: replay(trace, name, refinement) for name, trace in traces.items()}
    return rows, compare_level(rows, reference)


def load_level(folder, refinement):
    return {method: gzip.decompress((folder/f"{method}-{refinement}.txt.gz").read_bytes()).decode("ascii")
            for method in METHODS}


def analyze(folder):
    results, changes = {}, {}
    previous = None
    for n in LEVELS:
        rows, results[str(n)] = level(load_level(folder, n), n)
        if previous is not None:
            changes[f"{n//2}-{n}"] = compare_states(rows["direct"], previous)
        previous = rows["direct"]
    return dict(results=results, direct_changes=changes)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path, nargs="?", default=DATA)
    ap.add_argument("--level", type=int, choices=LEVELS)
    args = ap.parse_args()
    if args.level:
        _, summary = level(load_level(args.folder, args.level), args.level)
    else:
        summary = analyze(args.folder)
    print(json.dumps(summary, indent=2, allow_nan=False, sort_keys=True))
