"""Audit the fixed magnetic-blob surface records independently of the driver."""

import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
from typing import NamedTuple

N, STEPS, DT = 8, 16, 1 / 128
VOLUME, SOUND = 1 / N**3, math.sqrt(5 / 3 * 0.1)
GUIDE, LIMIT = 1 / 8, 1e-10
ZERO = (0., 0., 0.)


class Cell(NamedTuple):
    q: tuple  # Integrated mass, momentum, MHD energy.
    b: tuple
    g: tuple


def require(good, message):
    if not good:
        raise ValueError(message)


def add(*vectors):
    return tuple(map(math.fsum, zip(*vectors)))


def mul(a, vector):
    return tuple(a*x for x in vector)


def diff(a, b):
    return add(a, mul(-1, b))


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return y*w - z*v, z*u - x*w, x*v - y*u


def coordinates(i):
    return i % N, (i // N) % N, i // (N*N)


def centre(i):
    return tuple((j + 0.5) / N for j in coordinates(i))


def offset_cell(i):
    x, y, z = coordinates(i)
    return 4 <= x < 6 and 3 <= y < 6 and 4 <= z < 6


ARMS = [diff(centre(i), (0.5, 0.5, 0.5)) for i in range(N**3)]
REGIONS = {
    "core": {i for i, r in enumerate(ARMS) if math.hypot(*r) < 3/16},
    "offset": {i for i in range(N**3) if offset_cell(i)},
}


def face_inventory():
    """Each positive axis neighbour once, with the larger id lifted toward the smaller."""
    for i in range(N**3):
        for k, stride in enumerate((1, N, N*N)):
            if coordinates(i)[k] == N - 1:
                yield (i - (N - 1)*stride, i, *(int(j == k)*-1 for j in range(3)))
            else:
                yield i, i + stride, 0, 0, 0


FACES = sorted(face_inventory())


def numbers(stream, prefix, count):
    parts = stream.readline().split()
    require(parts[:len(prefix)] == prefix and len(parts) == len(prefix) + count,
            f"missing or malformed {' '.join(prefix)}")
    values = tuple(map(float, parts[len(prefix):]))
    require(all(map(math.isfinite, values)), "nonfinite data")
    return values


def frame(stream, step, case, seed_check=None):
    require(numbers(stream, ["FRAME", str(step)], 1) == (step * DT,), "clock")
    cells = []
    for i in range(N**3):
        values = numbers(stream, ["C", str(i)], 15)
        require(values[:3] == centre(i) and values[3] == VOLUME, "fixed coordinates and volume")
        cell = Cell(values[4:9], values[9:12], values[12:])
        m, *p, energy = cell.q
        require(m > 0 and energy > (math.hypot(*p)**2 / m + VOLUME*math.hypot(*cell.b)**2)/2,
                "nonpositive mass or internal energy")
        if case == "control":
            require(cell.g == ZERO, "acceleration on gravity-off branch")
        if step == 0:
            if seed_check is None:
                require(tuple(p) == ZERO and cell.b == (0, 0, GUIDE), "initial velocity or field")
            else:
                seed_check(i, cell)
        cells.append(cell)
    return cells


def gross(a, b):
    """Positive and negative integrals of the linear stage interpolant."""
    if a*b < 0:
        factor = DT / (2 * abs(b - a))
        return factor * max(a, b)**2, factor * min(a, b)**2
    signed = DT * (a + b) / 2
    return max(0., signed), max(0., -signed)


def transfer(values):
    first, second, actual, absolute = values[:5], values[5:10], values[10:15], values[15]
    require(mul(0.5 * DT, add(first, second)) == actual, "Heun exchange mismatch")
    forward, reverse = gross(first[0], second[0])
    require(math.isclose(forward + reverse, absolute, rel_tol=1e-12), "absolute exposure mismatch")
    return actual, forward, reverse


def kick_sources(before, after):
    """Reconstruct work from the two exterior states, without subtracting total energies."""
    source = []
    for sign, cell in ((1, before), (-1, after)):
        mass, *momentum, _ = cell.q
        impulse = mul(mass * DT/2, cell.g)
        mean_velocity = mul(1/mass, add(momentum, mul(sign/2, impulse)))
        work = math.fsum(p*v for p, v in zip(impulse, mean_velocity))
        source.append((0., *impulse, work))
    return add(*source)


def scales(q):
    p = q[0] * SOUND
    return q[0], p, p, p, q[4]


def discrepancy(change, expected, scale):
    return max(abs(a - b) / c for a, b, c in zip(change, expected, scale))


def state(cells, region):
    q = add(*(cells[i].q for i in region))
    angular = add(*(cross(ARMS[i], cells[i].q[1:4]) for i in region))
    b2 = [math.hypot(*cells[i].b)**2 for i in region]
    return dict(conserved=q, angular=angular, magnetic_energy=VOLUME * math.fsum(b2) / 2,
                peak_field=math.sqrt(max(b2)))


def balance(region, before, after, sources, faces, scale):
    """Cell moments need both the face-centred torque and the lever arm to each owner."""
    old, new = state(before, region), state(after, region)
    body = add(*(sources[i] for i in region))
    torque = add(*(cross(ARMS[i], sources[i][1:4]) for i in region))
    surface = (0.,) * 5
    face_torque = arm_torque = ZERO
    inward = [0., 0., 0.]
    outward = [0., 0., 0.]
    for (lo, hi), (q, forward, reverse) in faces.items():
        left, right = lo in region, hi in region
        if not (left or right):
            continue
        r = mul(0.5, add(ARMS[lo], ARMS[hi]))
        if left != right:
            # Positive q points out of lo. Report exchange into the volume.
            change = mul(1 if right else -1, q)
            surface = add(surface, change)
            face_torque = add(face_torque, cross(r, change[1:4]))
            axis = next(k for k in range(3) if ARMS[lo][k] != ARMS[hi][k])
            inward[axis] += forward if right else reverse
            outward[axis] += reverse if right else forward
        for i, sign in ((lo, -1), (hi, 1)):
            if i in region:
                arm_torque = add(arm_torque, cross(diff(ARMS[i], r), mul(sign, q[1:4])))
    # Both regions are strictly inside the box. No periodic seam touches either.
    delta = diff(new["conserved"], old["conserved"])
    angular = diff(new["angular"], old["angular"])
    expected = add(surface, body)
    angular_error = diff(angular, add(face_torque, arm_torque, torque))
    return dict(inward=inward, outward=outward, surface=surface, body=body,
                face_torque=face_torque, arm_torque=arm_torque, body_torque=torque,
                error=dict(
                    mass=abs(delta[0] - math.fsum(inward) + math.fsum(outward)) / scale[0],
                    conserved=discrepancy(delta, expected, scale),
                    angular=math.hypot(*angular_error) / scale[1]))


def summarize(region, initial, final, rows):
    start, end = state(initial, region), state(final, region)
    result = dict(initial=start, final=end,
                  magnetic_energy_ratio=end["magnetic_energy"] / start["magnetic_energy"],
                  peak_field_ratio=end["peak_field"] / GUIDE,
                  max_step_residual={key: max(row["error"][key] for row in rows)
                                     for key in rows[0]["error"]})
    for key in ("inward", "outward", "surface", "body", "face_torque", "arm_torque", "body_torque"):
        result[key] = add(*(row[key] for row in rows))
    scale = scales(start["conserved"])
    angular = diff(end["angular"], start["angular"])
    expected = add(result["face_torque"], result["arm_torque"], result["body_torque"])
    delta = diff(end["conserved"], start["conserved"])
    result["cumulative_residual"] = dict(
        angular=math.dist(angular, expected) / scale[1],
        conserved=discrepancy(delta, add(result["surface"], result["body"]), scale),
        mass=abs(delta[0] - math.fsum(result["inward"]) + math.fsum(result["outward"])) / scale[0])
    return result


def read_case(stream, case, *, spin=None, seed_check=None):
    if spin is None:
        require(seed_check is None, "stationary seed must use the original checks")
        tag, label = "BLOB_SURFACE_V1", case
    else:
        require(spin in ("plus", "minus") and seed_check is not None, "missing spin controls")
        tag, label = "BLOB_SPIN_V1", f"{spin}-{case}"
    require(numbers(stream, [tag, label, str(N), str(STEPS)], 1) == (DT,), "dt")
    initial = before = frame(stream, 0, case, seed_check)
    history = {name: [] for name in REGIONS}
    scale = {key: scales(state(initial, region)["conserved"]) for key, region in REGIONS.items()}
    worst = 0.
    for step in range(1, STEPS + 1):
        numbers(stream, ["STEP", str(step)], 0)
        faces = {}
        for key in FACES:
            values = numbers(stream, ["F", *map(str, key)], 16)
            faces[key[:2]] = transfer(values)
        after = frame(stream, step, case)
        sources = [kick_sources(a, b) for a, b in zip(before, after)]
        gains = sources.copy()
        for (lo, hi), (q, _, _) in faces.items():
            gains[lo], gains[hi] = diff(gains[lo], q), add(gains[hi], q)
        for i, (a, b) in enumerate(zip(before, after)):
            worst = max(worst, discrepancy(diff(b.q, a.q), gains[i], scales(initial[i].q)))
        for key, region in REGIONS.items():
            history[key].append(balance(region, before, after, sources, faces, scale[key]))
        before = after
    numbers(stream, ["END", str(STEPS)], 0)
    require(not stream.read(), "data after final marker")
    results = {key: summarize(region, initial, before, history[key]) for key, region in REGIONS.items()}
    field_rms = math.sqrt(math.fsum(math.dist(c.b, (0, 0, GUIDE))**2 for c in before) / N**3)
    return (dict(max_cell_step_residual=worst, regions=results, relative_field_rms=field_rms / GUIDE),
            [(c.q, c.b) for c in initial])


def link_stdout(path, case, result, *, prefix="magnetic"):
    stream = {}
    for line in path.read_text().splitlines():
        key, value = line.split()
        require(key not in stream, f"duplicate stdout metric {key}")
        stream[key] = value
    require(stream["case"] == f"{prefix}-{case}", "wrong case in stdout")
    core = result["regions"]["core"]
    for key, value in (("initial_core_mass", core["initial"]["conserved"][0]),
                       ("core_mass", core["final"]["conserved"][0]),
                       ("relative_field_rms", result["relative_field_rms"])):
        require(math.isclose(float(stream[key]), value, rel_tol=1e-12), f"stdout mismatch for {key}")
    result["stdout_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return stream


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gravity", type=Path)
    parser.add_argument("control", type=Path)
    parser.add_argument("gravity_stdout", type=Path)
    parser.add_argument("control_stdout", type=Path)
    args = parser.parse_args()
    cases, failed = {}, []
    for case in ("gravity", "control"):
        path = getattr(args, case)
        opener = gzip.open if path.suffix == ".gz" else open
        with opener(path, "rt", encoding="ascii") as stream:
            result, initial = read_case(stream, case)
        if case == "gravity":
            seed = initial
        else:
            require(initial == seed, "initial states differ")
        result["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        link_stdout(getattr(args, case + "_stdout"), case, result)
        if result["max_cell_step_residual"] > LIMIT:
            failed.append(f"{case} cell balance")
        for key, region in result["regions"].items():
            for kind in ("max_step_residual", "cumulative_residual"):
                for quantity, error in region[kind].items():
                    if error > LIMIT:
                        failed.append(f"{case} {key} {kind} {quantity}")
        cases[case] = result
    print(json.dumps(dict(schema="blob-surface-v1", cases=cases, failed=failed),
                     indent=2, allow_nan=False))
    return bool(failed)


if __name__ == "__main__":
    raise SystemExit(main())
