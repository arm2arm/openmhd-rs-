"""Reconstruct the native C03 gas and induction updates from shared face exchanges."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
import json
import math
from pathlib import Path

from evolution_inputs import sha
from review_evolution import initial_scales
from review_initial import BUDGET_LIMIT, LOCAL_LIMIT, MEAN_LIMIT, maximum, number, opposed_faces, require
from voronoi_cartesian_remap import c03_origin_points, unpack_snapshot


PARAMETERS = (1 / 4, -3 / 16, 1 / 8)


@dataclass(frozen=True)
class State:
    volume: float
    conserved: tuple
    magnetic: tuple


def product_axes(n, time):
    axes = []
    for speed in PARAMETERS:
        centers = [(i + 0.5) / n for i in range(n)]
        centers = [x + time * speed * (x - 0.25 if x < 0.5 else 0.75 - x) for x in centers]
        left = [centers[-1] - 1, *centers[:-1]]
        right = [*centers[1:], centers[0] + 1]
        axes.append([(x, (a - x) / 2, (b - x) / 2) for x, a, b in zip(centers, left, right)])
    return axes


def owner_index(i, n):
    return i % n, i // n % n, i // n**2


def face_inventory(owners, n):
    keys = set()
    for i, owner in enumerate(owners):
        for axis, stride in enumerate((1, n, n**2)):
            seam = owner_index(i, n)[axis] == n - 1
            peer = owners[i + stride * (1 - n if seam else 1)]
            image = tuple(int(seam and axis == k) for k in range(3))
            keys.add((owner, peer, image) if owner < peer else (peer, owner, tuple(-x for x in image)))
    return keys


def review_stage(lines, owners, faces, old, volumes, metrics, scales, field_scale):
    contributions = defaultdict(list)
    expected = set(faces)
    for _ in faces:
        row = next(lines, b"").split()
        require(len(row) == 14 and row[0] == b"EXCHANGE", "eight-channel shared exchange")
        lo, hi = row[1].decode("ascii"), row[2].decode("ascii")
        key = lo, hi, tuple(map(int, row[3:6]))
        require(key in expected, "unique face with canonical owners and image")
        expected.remove(key)
        values = tuple(map(number, row[6:]))
        contributions[lo].append(tuple(-value for value in values))
        contributions[hi].append(values)

    updated = {}
    for owner in owners:
        row = next(lines, b"").split()
        require(len(row) == 14 and row[:2] == [b"STAGE_CELL", owner.encode()],
                "complete canonical stage cells")
        v, *values = map(number, row[2:])
        cell = State(v, tuple(values[:5]), tuple(values[5:8]))
        delta = [math.fsum(channel) for channel in zip(*contributions[owner])]
        previous = old[owner]
        gas = [q + x for q, x in zip(previous.conserved, delta[:5])]
        induction = [previous.volume * b + x for b, x in zip(previous.magnetic, delta[5:])]
        require(v > 0 and cell.conserved[0] > 0 and cell.conserved[-1] > 0, "positive stage material")
        metrics["volume_relative_error"] = max(metrics["volume_relative_error"], abs(v / volumes[owner] - 1))
        metrics["gas_exchange_error"] = max(metrics["gas_exchange_error"], max(
            abs(q - got) / (s * v) for q, got, s in zip(gas, cell.conserved, scales)))
        metrics["induction_exchange_error"] = max(metrics["induction_exchange_error"],
            maximum(induction, [v * b for b in values[8:]]) / (field_scale * v))
        updated[owner] = cell
    return updated


def review_endpoint(snapshot, n, old, faces, axes):
    cells, time = unpack_snapshot(snapshot, n)
    require(cells.keys() == old.keys(), "same endpoint owners")
    bounds = {}
    for i, (owner, c) in enumerate(cells.items()):
        state = old[owner]
        require((c.volume, c.conserved, c.magnetic) == (state.volume, state.conserved, state.magnetic),
                "endpoint matches final corrector cells")
        box = [axis[j] for axis, j in zip(axes, owner_index(i, n))]
        expected = tuple(x for x, _, _ in box)
        lifted = [float(p) + w for p, w in zip(c.point, c.winding)]
        require(all(0 <= p < 1 for p in c.point) and maximum(lifted, expected) <= LOCAL_LIMIT,
                "independently advected generator position")
        bounds[owner] = [(lo, hi) for _, lo, hi in box]
    face_ids = defaultdict(list)
    seen = set()
    div = [[], [], []]
    for line in snapshot.splitlines()[1:-1]:
        row = line.split()
        if row[0] == b"CELL":
            owner = row[1].decode("ascii")
            centroid = [(lo + hi) / 2 for lo, hi in bounds[owner]]
            require(maximum(list(map(number, row[8:11])), centroid) <= LOCAL_LIMIT,
                    "independent Voronoi box centroid")
            for samples, word in zip(div, row[26:29]):
                samples.append(number(word)**2)
            continue
        require(row[0] == b"POLYGON" and len(row) == 21 and row[8] == b"4", "complete rectangular polygon")
        owner, peer = row[1].decode("ascii"), row[4].decode("ascii")
        index, sign = int(row[2]), int(row[3])
        image = tuple(map(int, row[5:8]))
        canonical = ((owner, peer, image) if sign == 1
                     else (peer, owner, tuple(-x for x in image)))
        require(sign in (-1, 1) and canonical in faces, "expected oriented face and periodic image")
        seen.add(canonical)
        face_ids[index].append((owner, peer, image, sign))
        left, right = cells[owner], cells[peer]
        displacement = [float(b - a) + j - i + w
                        for a, b, i, j, w in zip(left.point, right.point, left.winding, right.winding, image)]
        axis = max(range(3), key=lambda k: abs(displacement[k]))
        j, k = (axis + 1) % 3, (axis + 2) % 3
        positive = displacement[axis] > 0
        raw = list(map(number, row[9:]))
        vertices = list(zip(raw[::3], raw[1::3], raw[2::3]))
        box = bounds[owner]
        area = math.fsum(a[j] * b[k] - a[k] * b[j]
                         for a, b in zip(vertices, vertices[1:] + vertices[:1])) / 2
        target_area = (box[j][1] - box[j][0]) * (box[k][1] - box[k][0])
        require(all(abs(v[axis] - box[axis][positive]) <= LOCAL_LIMIT
                    and all(min(abs(v[h] - edge) for edge in box[h]) <= LOCAL_LIMIT for h in (j, k))
                    for v in vertices)
                and abs(area / target_area - (1 if positive else -1)) <= LOCAL_LIMIT,
                "independent face bounds, area and outward winding")
    opposed_faces(face_ids, len(faces))
    require(seen == faces, "whole shared face inventory")
    return time, [math.sqrt(math.fsum(values) / n**3) for values in div]


def measure(initial, audit):
    initial_lines = initial.splitlines()
    lines = iter(audit.splitlines())
    header = next(lines, b"").split()
    require(len(header) == 6 and header[0] == b"openmhd-c03-cartesian-face-audit-v1"
            and header[4] == b"separable", "separable C03 face audit")
    n, threads, cap_count = int(header[2]), int(header[3]), int(header[5])
    require(n in (8, 16, 32, 64) and threads > 0 and cap_count > 0
            and initial_lines[0].split()[1] == header[1], "same initial C03 fixture")
    owners = list(c03_origin_points(initial, n))
    initial_state = {}
    for owner, row in zip(owners, initial_lines[2:-1]):
        v, *data = map(number, row.split()[5:])
        initial_state[owner] = State(v, tuple(data[:5]), tuple(data[9:12]))
    initial_totals = [math.fsum(c.conserved[k] for c in initial_state.values()) for k in range(5)]
    scales = initial_scales(initial_totals)
    model = list(map(number, initial_lines[1].split()[1:]))
    row = next(lines, b"").split()
    require(len(row) == 16 and row[0] == b"EVOLUTION", "audit timestep and model inventory")
    end, cap, gamma, field_scale, *data = map(number, row[1:])
    require(0 < end <= model[1] and cap == end / cap_count and gamma == model[0]
            and field_scale == model[2] and data[:3] == list(PARAMETERS)
            and data[3:6] == model[3:] and maximum(data[6:], scales) <= LOCAL_LIMIT,
            "same model, motion law and conservation scales")

    old = initial_state
    faces = face_inventory(owners, n)
    metrics = dict.fromkeys(("volume_relative_error", "gas_exchange_error", "induction_exchange_error",
                             "stage_budget_error", "stage_mean_error", "stage_gcl_error",
                             "stage_primitive_summary_error"), 0.)
    min_rho, min_p = math.inf, math.inf
    step = 0
    time = 0.
    while time < end:
        step += 1
        predictor_clock = None
        for label in (b"predictor", b"corrector"):
            row = next(lines, b"").split()
            require(len(row) == 23 and row[:3] == [b"STAGE", str(step).encode(), label]
                    and int(row[5]) == len(faces), "complete predictor and corrector stages")
            start, stop, dt, cfl, _, gcl, _, rho, p, *data = map(number, row[6:])
            require(start == time and time < stop <= end and dt == min(cap, cfl, end - time)
                    and stop == time + dt and min(rho, p) > 0, "CFL and positivity")
            clock = start, stop, dt, cfl
            require(predictor_clock is None or predictor_clock == clock, "matched stage clock")
            predictor_clock = clock
            axes = product_axes(n, stop)
            volumes = {owner: math.prod(axis[j][2] - axis[j][1] for axis, j in zip(axes, owner_index(i, n)))
                       for i, owner in enumerate(owners)}
            updated = review_stage(lines, owners, faces, old, volumes, metrics, scales, field_scale)
            totals = [math.fsum(c.conserved[k] for c in updated.values()) for k in range(5)]
            budget = max(abs(q - a) / s for q, a, s in zip(totals, initial_totals, scales))
            require(max(abs(q - t) / s for q, t, s in zip(totals, data[:5], scales)) <= BUDGET_LIMIT,
                    "stage totals agree with native summary")
            mean = [math.fsum(c.volume * c.magnetic[k] for c in updated.values()) for k in range(3)]
            mean_error = maximum(mean, model[3:]) / field_scale
            require(maximum(mean, data[5:]) / field_scale <= MEAN_LIMIT, "actual stage mean field")
            independent_rho, independent_p = math.inf, math.inf
            for c in updated.values():
                mass, px, py, pz, energy = c.conserved
                density = mass / c.volume
                kinetic = math.fsum(p**2 for p in (px, py, pz)) / (2 * mass * c.volume)
                magnetic = math.fsum(b**2 for b in c.magnetic) / 2
                pressure = (gamma - 1) * (energy / c.volume - kinetic - magnetic)
                independent_rho = min(independent_rho, density)
                independent_p = min(independent_p, pressure)
            require(min(independent_rho, independent_p) > 0, "positive independently recovered gas state")
            primitive_error = max(abs(rho - independent_rho) / scales[0], abs(p - independent_p) / scales[-1])
            require(primitive_error <= LOCAL_LIMIT, "same primitive minima in stage summary")
            metrics["stage_budget_error"] = max(metrics["stage_budget_error"], budget)
            metrics["stage_mean_error"] = max(metrics["stage_mean_error"], mean_error)
            metrics["stage_gcl_error"] = max(metrics["stage_gcl_error"], gcl)
            metrics["stage_primitive_summary_error"] = max(metrics["stage_primitive_summary_error"], primitive_error)
            min_rho, min_p = min(min_rho, rho), min(min_p, p)
        time = stop
        old = updated
    require(metrics["volume_relative_error"] <= LOCAL_LIMIT
            and max(metrics[k] for k in ("gas_exchange_error", "induction_exchange_error",
                                         "stage_budget_error", "stage_gcl_error")) <= BUDGET_LIMIT
            and metrics["stage_mean_error"] <= MEAN_LIMIT, "geometry, exchange and conservation gates")
    snapshot = b"\n".join(lines) + b"\n"
    require(snapshot.splitlines()[0].split()[:4] == [b"C03_SNAPSHOT", str(step).encode(),
                str(n**3).encode(), str(len(faces)).encode()], "exact final snapshot inventory")
    endpoint_time, divergence = review_endpoint(snapshot, n, old, faces, product_axes(n, end))
    require(endpoint_time == end, "same completed physical endpoint")
    deformation = max(abs(cell.volume / initial_state[owner].volume - 1) for owner, cell in old.items())
    require(deformation > LOCAL_LIMIT, "nontrivial volume change on separable mesh")
    return snapshot, dict(
        fixture=header[1].decode(), n=n, threads=threads, end_time=end, steps=step,
        shared_faces_per_stage=len(faces), audited_exchanges=2 * step * len(faces),
        minimum_stage_density=min_rho, minimum_stage_pressure=min_p,
        maximum_relative_volume_change=deformation, endpoint_divergence_rms=divergence,
        initial_sha256=sha(initial), audit_sha256=sha(audit), endpoint_sha256=sha(snapshot), **metrics,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial", type=Path)
    parser.add_argument("audit", type=Path)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    snapshot, result = measure(args.initial.read_bytes(), args.audit.read_bytes())
    with args.snapshot.open("xb") as stream:
        stream.write(snapshot)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
