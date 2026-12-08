"""Verify a projected-initial C03 export from independent analytic integrals.

The frozen C03 profile (`--projected-initial-v1`) adds `V |B_target|^2 / 2` to
the registered gas integrals in the selected frame and projects the field onto
the analytic cell-average target. This reader recomputes the gas integrals from
endpoint antiderivatives, applies the frame velocity independently, and checks
each exported cell, the recovered pressure and the magnetic mean. For field
advection the target file is checked against freshly computed F02 intervals.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path

from review_c03_initial import BLAST, GAMMA, VORTEX, expected, initial_model
from review_evolution import RawLines
from review_initial import LOCAL_LIMIT, MEAN_LIMIT, maximum, number, require


SPHERE = "c03-field-advection-v1:sphere"
TUBE = "c03-field-advection-v1:tube_z"
ADVECTION = {SPHERE: "sphere", TUBE: "tube_z"}
FIXTURES = (BLAST, VORTEX, SPHERE, TUBE)
FIXTURE_END = {BLAST: 0.02, VORTEX: 1.0, SPHERE: 1.0, TUBE: 1.0}
FLOW = (1.0, 0.5, -0.25)
AMPLITUDE = 1e-3
RIGID = (0.5, -0.25, 0.125)
# Registered laboratory generator velocity and the frame shift added to the fluid,
# the generators and the reference frame.
MOTIONS = {
    "fixed": ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
    "rigid-rest": (RIGID, tuple(-v for v in RIGID)),
    "boost-b1": ((2.0, -1.0, 0.5), (2.0, -1.0, 0.5)),
    "boost-b2": ((10.0, 7.0, -3.0), (10.0, 7.0, -3.0)),
}
HEADER = b"openmhd-c03-projected-initial-v1"
TARGET_SCHEMA = "openmhd-c03-f02-targets-v1"
SCHEMA = "openmhd-c03-projected-initial-review-v1"


def projected_model(name):
    if name in ADVECTION:
        return GAMMA, 1.0, AMPLITUDE, 0.0, 0.0, 0.0
    return initial_model(name)


def gas_density(name, center, width):
    """Cell-mean gas integrals per volume, the gas pressure and the analytic field target."""
    if name in ADVECTION:
        q = (1.0, *FLOW, 1.0 / (GAMMA - 1) + math.fsum(v * v for v in FLOW) / 2)
        return q, 1.0, None
    q, _, pressure, target = expected(name, center, width)
    return q, pressure, target


def shift_frame(q, shift):
    rho, *momentum, energy = q
    work = math.fsum(s * m for s, m in zip(shift, momentum))
    kinetic = rho * math.fsum(s * s for s in shift) / 2
    return (rho, *(m + rho * s for m, s in zip(momentum, shift)), math.fsum((energy, work, kinetic)))


def load_targets(path, name, n, *, recompute=True):
    """Parse the driver's F02 targets and check each midpoint inside fresh intervals."""
    body = Path(path).read_bytes()
    lines = body.decode("ascii").splitlines()
    field = ADVECTION[name]
    require(body.endswith(b"\n") and len(lines) == n**3 + 2
            and lines[0] == f"{TARGET_SCHEMA} {field} {n}" and lines[-1] == f"END {n**3}",
            "complete F02 target inventory")
    middle = []
    for i, line in enumerate(lines[1:-1]):
        words = line.split()
        require(len(words) == 5 and words[:2] == ["CELL", f"{303:016x}{i:016x}"], "canonical F02 target owner")
        middle.append(tuple(number(word.encode()) for word in words[2:]))
    record = dict(label=f"{field}:{hashlib.sha256(body).hexdigest()}", sha256=hashlib.sha256(body).hexdigest(),
                  bytes=len(body), midpoints=middle)
    if recompute:
        from f02_targets import intervals

        lower, upper, info = intervals(field, n, 0)
        inside = all(lo <= m <= hi for row, lows, highs in zip(middle, lower.tolist(), upper.tolist())
                     for m, lo, hi in zip(row, lows, highs))
        require(inside, "each F02 target lies in its independently recomputed interval")
        record.update(evaluator=info, recomputed=True)
    return record


def read_projected_initial(stream, name, n, motion, *, targets=None, threads=None):
    header = stream.line().split()
    label = targets["label"].encode() if targets is not None else b"-"
    require(name in FIXTURES and motion in MOTIONS and (targets is not None) == (name in ADVECTION),
            "registered projected fixture, motion and target file")
    require(len(header) == 7 and header[0] == HEADER
            and header[1:3] == [name.encode(), str(n).encode()] and header[3].isdigit()
            and not header[3].startswith(b"0") and (threads is None or header[3] == str(threads).encode())
            and header[4:] == [motion.encode(), str(n**3).encode(), label], "same projected fixture, frame and mesh")
    gamma, stop, scale, *mean = projected_model(name)
    model = stream.line().split()
    require(len(model) == 7 and model[0] == b"MODEL" and maximum(list(map(number, model[1:])),
            [gamma, stop, scale, *mean]) <= LOCAL_LIMIT, "initial EOS, endpoint and mean field")
    velocity, shift = MOTIONS[motion]
    frame = stream.line().split()
    require(len(frame) == 7 and frame[0] == b"FRAME" and tuple(map(number, frame[1:])) == (*velocity, *shift),
            "registered frame velocity")
    width = 1 / n
    field, totals, deviations, pressures = [[] for _ in range(3)], [[] for _ in range(5)], [], []
    largest_material, largest_pressure, largest_deviation, largest_gas_pressure = 0.0, 0.0, 0.0, 0.0
    for i in range(n**3):
        row = stream.line().split()
        require(len(row) == 20 and row[:2] == [b"CELL", f"{303:016x}{i:016x}".encode()],
                "complete canonical cell inventory")
        x, y, z, volume, *values = map(number, row[2:])
        center = tuple((index + 0.5) * width for index in (i % n, (i // n) % n, i // n**2))
        require((x, y, z) == center and volume == width**3, "registered Cartesian integrals")
        q, a, phi, b, rho, p = values[:5], values[5:8], values[8], values[9:12], values[12], values[13]
        gas, gas_pressure, target = gas_density(name, center, width)
        if targets is not None:
            target = targets["midpoints"][i]
        framed = shift_frame(gas, shift)
        wanted = (*framed[:4], framed[4] + math.fsum(t * t for t in target) / 2)
        error = maximum([value / volume for value in q], wanted)
        largest_material = max(largest_material, error)
        # The solver recovers pressure with its discrete field; compare that too.
        density = q[0] / volume
        momentum = [value / volume for value in q[1:4]]
        recovered = (GAMMA - 1) * math.fsum((q[4] / volume, -math.fsum(m * m for m in momentum) / (2 * density),
                                             -math.fsum(c * c for c in b) / 2))
        pressure_error = max(abs(p - recovered), abs(rho - density))
        largest_pressure = max(largest_pressure, pressure_error)
        largest_gas_pressure = max(largest_gas_pressure, abs(recovered - gas_pressure))
        require(error <= LOCAL_LIMIT and pressure_error <= LOCAL_LIMIT
                and phi == 0 and all(map(math.isfinite, a)) and min(rho, p) > 0,
                "material integrals in the frame, recovered pressure and gas positivity")
        deviation = math.dist(b, target)
        largest_deviation = max(largest_deviation, deviation / scale)
        deviations.append(deviation * volume / scale)
        for data, item in zip(field, b):
            data.append(item * volume)
        for data, item in zip(totals, q):
            data.append(item)
        pressures.append(p * volume)
    measured_mean = list(map(math.fsum, field))
    require(math.dist(mean, measured_mean) <= MEAN_LIMIT * scale, "projected magnetic mean")
    require(stream.line().split() == [b"END", str(n**3).encode()], "complete projected initial export")
    conserved = list(map(math.fsum, totals))
    return dict(cells=n**3, motion=motion, frame_velocity=list(velocity), frame_shift=list(shift),
                mean_field=measured_mean, conserved_totals=conserved, mean_pressure=math.fsum(pressures),
                minimum_pressure=min(pressures) / width**3, max_material_error=largest_material,
                max_pressure_error=largest_pressure, max_gas_pressure_deviation=largest_gas_pressure,
                max_target_deviation_over_scale=largest_deviation,
                target_l1_over_scale=math.fsum(deviations))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("fixture", choices=FIXTURES)
    parser.add_argument("n", type=int)
    parser.add_argument("motion", choices=tuple(MOTIONS))
    parser.add_argument("--targets", type=Path)
    args = parser.parse_args()
    targets = None if args.targets is None else load_targets(args.targets, args.fixture, args.n)
    with args.export.open("rb") as stream:
        raw = RawLines(stream)
        result = read_projected_initial(raw, args.fixture, args.n, args.motion, targets=targets)
        require(not raw.line(), "unexpected record after the projected export")
    if targets is not None:
        result["targets"] = {k: v for k, v in targets.items() if k != "midpoints"}
    print(json.dumps(dict(schema=SCHEMA, passed=True, fixture=args.fixture, n=args.n,
                          export=dict(bytes=raw.size, sha256=raw.hash.hexdigest()), **result),
                     sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
