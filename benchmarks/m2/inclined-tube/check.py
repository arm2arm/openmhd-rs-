"""Independently reduce the §6.9 tube controls. No solver imports."""

import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path

N, STEPS, DT = 16, 64, 1 / 1024
COUNT, VOLUME = 2 * N**3, 1 / N**3
FLOW, BOOST = (1, 1, 2), (2, -1, 0.5)
SPEED = {"seed": (0, 0, 0), "fixed": (0, 0, 0), "comoving": FLOW, "boost": BOOST}
FIELD, GAMMA = 1e-3, 5 / 3


def require(good, message):
    if not good:
        raise ValueError(message)


def source(x, y, z):
    """Eq. 109 transposed, then Eq. 110 and its continuum curl off the cusp."""
    root = math.sqrt(5)
    u, v = math.remainder(2 * x + z, 2) / root, math.remainder(y, 1)
    r = math.hypot(u, v)
    strength = FIELD * max(0, 0.3 - r)
    a = (-strength / root, 0, 2 * strength / root)
    if 0 < r < 0.3:
        b = (-2 * v / root, u, -v / root)
        return a, tuple(q * FIELD / r for q in b)
    return a, (0, 0, 0)


def position(i):
    return i % N, (i // N) % N, i // (N * N)


def index(x, y, z):
    return x % N + N * (y % N + N * (z % (2 * N)))


def previous(i, motion, steps=STEPS):
    """Integer translation in the fluid frame relative to the moving lattice."""
    require(steps in (STEPS, 1024) and motion in ("fixed", "comoving", "boost"),
            "unexpected translation")
    shift = steps // STEPS
    if motion == "comoving":
        return i
    x, y, z = position(i)
    return index(x - shift, y - shift, z - 2 * shift)


def record(stream, prefix, count):
    parts = stream.readline().split()
    require(parts[:len(prefix)] == prefix and len(parts) == len(prefix) + count,
            f"missing or malformed {' '.join(prefix)}")
    q = tuple(map(float, parts[len(prefix):]))
    require(all(map(math.isfinite, q)), f"nonfinite {' '.join(prefix)}")
    return q


def frame(stream, motion, step):
    time, = record(stream, ["FRAME", str(step)], 1)
    require(time == step * DT, "wrong sample clock")
    rows = []
    velocity = tuple(a + b for a, b in zip(FLOW, BOOST)) if motion == "boost" else FLOW
    correlation = []
    for i in range(COUNT):
        q = record(stream, ["C", str(i)], 19)
        xyz = tuple((j + 0.5) / N + u * time for j, u in zip(position(i), SPEED[motion]))
        require(math.dist(q[:3], xyz) <= 1e-12 and q[3] == VOLUME, f"geometry {step} {i}")
        # x y z volume m px py pz E Ax Ay Az Bx By Bz divLS divMean divLimited p
        vol, mass = q[3:5]
        require(mass > 0 and q[18] > 0, "nonpositive primitive")
        kinetic = math.fsum(p*p for p in q[5:8]) / (2 * mass)
        magnetic = vol * math.fsum(b*b for b in q[12:15]) / 2
        pressure = (GAMMA - 1) * (q[8] - kinetic - magnetic) / vol
        require(math.isclose(q[18], pressure, rel_tol=1e-12), "inconsistent total energy")
        if step == 0:
            a, b = source(*xyz)
            require(math.dist(a, q[9:12]) <= 1e-12 * FIELD, "wrong initial potential")
            require(mass == vol and tuple(p / mass for p in q[5:8]) == velocity
                    and abs(pressure - 1) <= 1e-12, "wrong initial gas")
            correlation.append(math.fsum(x*y for x, y in zip(q[12:15], b)))
        rows.append(q)
    if step == 0:
        require(math.fsum(correlation) > 0, "initial curl has wrong sign or vanishes")
    return rows


def magnetic(rows, initial_b2):
    # All volumes were checked individually before the arithmetic mean.
    b2 = math.fsum(b*b for q in rows for b in q[12:15]) / len(rows)
    axial = math.fsum(abs(2*q[14] - q[12]) for q in rows) / (math.sqrt(5) * len(rows))
    return dict(energy_over_initial=b2 / initial_b2,
                mean_abs_axial_over_initial_rms=axial / math.sqrt(initial_b2))


def totals(rows):
    return [math.fsum(q[j] for q in rows) for j in range(4, 9)]


def measures(rows, initial, step):
    values = totals(rows)
    mass, *_, energy = initial
    scales = [mass, *([math.sqrt(2 * mass * energy)] * 3), energy]
    drift = max(abs(a - b) / s for a, b, s in zip(values, initial, scales))
    mean = math.hypot(*(math.fsum(q[j] for q in rows) / COUNT for j in range(12, 15)))
    divergence = [math.sqrt(math.fsum(q[j]**2 for q in rows) / COUNT) for j in range(15, 18)]
    return dict(step=step, time=step*DT, budget=drift, mean_over_scale=mean/FIELD,
                divergence_rms=divergence, conserved=values)


def read_case(stream, motion, *, crossing=False):
    steps = 0 if motion == "seed" else (1024 if crossing else STEPS)
    cadence = STEPS if crossing else 8
    dt, = record(stream, ["INCLINED_TUBE_V1", motion, str(N), str(steps)], 1)
    require(dt == DT, "step size")
    first = frame(stream, motion, 0)
    initial = totals(first)
    b2 = math.fsum(b*b for q in first for b in q[12:15]) / COUNT
    continuum = FIELD**2 * math.pi * 0.3**2 * math.sqrt(5) / 2
    history = []
    stages = []
    last = first
    for step in range(steps + 1):
        if step:
            for stage in range(2):
                stages.append(record(stream, ["S", str(step), str(stage)], 5))
            if step % cadence:
                continue
            last = frame(stream, motion, step)
        history.append(dict(**measures(last, initial, step), **magnetic(last, b2)))
    record(stream, ["END", str(steps)], 0)
    require(not stream.read(), "trailing data")
    failed = []
    if max(sample["budget"] for sample in history) > 1e-10:
        failed.append("budget")
    if max(sample["mean_over_scale"] for sample in history) > 1e-9:
        failed.append("sampled mean")
    result = dict(history=history, initial_mean_b2=b2,
                  initial_energy_over_continuum=b2 / continuum, failed=failed)
    if stages:
        density, pressure, mean, gcl, residual = zip(*stages)
        result["stages"] = dict(count=len(stages), min_density=min(density),
                                min_pressure=min(pressure), max_mean=max(mean),
                                max_gcl=max(gcl), max_projection=max(residual))
        for name, valid in (("positivity", min(density) > 0 and min(pressure) > 0),
                            ("mean field", min(mean) >= 0 and max(mean) <= 1e-9),
                            ("geometric conservation", min(gcl) >= 0 and max(gcl) <= 1e-12),
                            ("projection", min(residual) >= 0 and max(residual) <= 1e-9)):
            if not valid:
                failed.append(name)
        result["translated_initial_vector_l1_over_scale"] = math.fsum(
            math.dist(q[12:15], first[previous(i, motion, steps)][12:15]) for i, q in enumerate(last)
        ) / (COUNT * FIELD)
    return result, [q[12:15] for q in first], last


def undo_boost(q):
    mass, px, py, pz, energy = q[4:9]
    momentum = (px, py, pz)
    work = math.fsum(b*p for b, p in zip(BOOST, momentum))
    kinetic = mass * math.fsum(b*b for b in BOOST) / 2
    return (mass, *(p - mass*b for b, p in zip(BOOST, momentum)), energy - work + kinetic)


def boost_errors(fixed, boosted):
    pairs = list(zip(fixed, boosted))
    material = [undo_boost(q) for q in boosted]
    return dict(
        magnetic_l1_over_scale=math.fsum(math.dist(a[12:15], b[12:15]) for a, b in pairs)
        / (COUNT * FIELD),
        conserved_density_component_l1=[
            math.fsum(abs(a[4+j] - b[j]) for a, b in zip(fixed, material)) / (COUNT * VOLUME)
            for j in range(5)],
        pressure_l1=math.fsum(abs(a[18] - b[18]) for a, b in pairs) / COUNT,
    )


def reduce_cases(paths, *, crossing=False):
    require(not crossing or len(paths) == 4, "crossing needs the three trajectories and seed")
    require(len(paths) in (1, 4), "supply seed alone or seed fixed comoving boost in order")
    results = {}
    endpoints = {}
    for motion, path in zip(SPEED, paths):
        opener = gzip.open if path.suffix == ".gz" else open
        with opener(path, "rt", encoding="ascii") as stream:
            result, initial, endpoints[motion] = read_case(stream, motion, crossing=crossing)
        if motion == "seed":
            seed = initial
        else:
            require(initial == seed, f"{motion} initial magnetic field differs from preflight")
        result["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        results[motion] = result
    failed = [f"{motion}: {failure}" for motion, row in results.items() for failure in row["failed"]]
    schema = "inclined-tube-crossing-v1" if crossing else "inclined-tube-control-v1"
    report = dict(schema=schema, cases=results, failed=failed)
    if "boost" in endpoints:
        report["boost"] = boost_errors(endpoints["fixed"], endpoints["boost"])
        if report["boost"]["magnetic_l1_over_scale"] > 1e-3:
            failed.append("boost: magnetic field")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help="seed [fixed comoving boost]")
    parser.add_argument("--crossing", action="store_true", help="require t=1 and 17 full frames")
    options = parser.parse_args()
    report = reduce_cases(options.paths, crossing=options.crossing)
    print(json.dumps(report, indent=2, allow_nan=False))
    return bool(report["failed"])


if __name__ == "__main__":
    raise SystemExit(main())
