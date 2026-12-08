"""Conservatively project a periodic Voronoi snapshot onto Cartesian comparison cells."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from itertools import product
import json
import math
from pathlib import Path

import numpy as np

from evolution_inputs import catalog_rows, sha
from galaxy_geometry3_general_reference import cross, det, polygon, sub
from jitter_geometry import PeriodicCover
from review_evolution import initial_scales
from review_initial import BUDGET_LIMIT, LOCAL_LIMIT, number, require


CHANNELS = ("dens", "mom1", "mom2", "mom3", "Etot", "press", "Bcc1", "Bcc2", "Bcc3", "magnetic_energy")
SCHEMA = "openmhd-c03-voronoi-cartesian-remap-v1"


@dataclass(frozen=True)
class CellState:
    point: tuple
    winding: tuple
    volume: float
    conserved: tuple
    pressure: float
    magnetic: tuple


def volume(faces):
    # The oriented boundary formula works in any lifted chart. Keeping
    # the signs preserves cancellation when the origin lies outside.
    tetrahedra = (det((face[0], a, b)) for face in faces for a, b in zip(face[1:-1], face[2:]))
    result = sum(tetrahedra, Fraction(0)) / 6
    require(result >= 0, "outward overlap boundary")
    return result


def clip(faces, axis, plane, sign):
    """Keep the halfspace sign * (x[axis] - plane) <= 0 and close its cap."""
    if not faces:
        return ()
    offsets = {p: sign * (p[axis] - plane) for face in faces for p in face}
    if max(offsets.values()) <= 0:
        return faces
    if min(offsets.values()) >= 0:
        return ()
    kept = []
    cap = set()
    for face in faces:
        loop = []
        for a, b in zip(face, (*face[1:], face[0])):
            da, db = offsets[a], offsets[b]
            if da <= 0:
                loop.append(a)
            if (da < 0 < db) or (db < 0 < da):
                t = Fraction(da, da - db)
                loop.append(tuple(x + t * (y - x) for x, y in zip(a, b)))
        cap.update(p for p in loop if p[axis] == plane)
        if len(loop) >= 3 and any(
            any(cross(sub(a, loop[0]), sub(b, loop[0]))) for a, b in zip(loop[1:-1], loop[2:])
        ):
            kept.append(tuple(loop))
    vertices = sorted(cap)
    normal = tuple(sign if i == axis else 0 for i in range(3))
    loop = polygon(range(len(vertices)), vertices, normal)
    require(loop, "an interior plane cut must have a positive closing face")
    kept.append(tuple(vertices[i] for i in loop))
    return tuple(kept)


def axis_bins(faces, axis, n):
    values = [p[axis] for face in faces for p in face]
    return range(math.floor(n * min(values)), math.ceil(n * max(values)))


def slices(faces, axis, n):
    for i in axis_bins(faces, axis, n):
        low, high = Fraction(i, n), Fraction(i + 1, n)
        piece = clip(clip(faces, axis, low, -1), axis, high, 1)
        if piece:
            yield i, piece


def overlaps(faces, n):
    """Exact positive intersections, folded from lifted boxes into the unit torus."""
    weights = defaultdict(Fraction)
    for i, x in slices(faces, 0, n):
        for j, y in slices(x, 1, n):
            for k, z in slices(y, 2, n):
                part = volume(z)
                if part:
                    weights[i % n, j % n, k % n] += part
    require(sum(weights.values(), Fraction(0)) == volume(faces), "source cell overlap volume closure")
    return weights


def unpack_snapshot(snapshot, n):
    lines = snapshot.splitlines()
    require(bool(lines), "nonempty Voronoi endpoint")
    header = lines[0].split()
    cell_words = {b"SNAPSHOT": 40, b"C03_SNAPSHOT": 29}
    require(len(header) == 5 and header[0] in cell_words, "same native snapshot grammar")
    step, owners, faces = map(int, header[1:4])
    time = number(header[4])
    require(step >= 0 and time >= 0 and owners == n**3 and faces > 0
            and lines[-1] == f"END_SNAPSHOT {step}".encode()
            and len(lines) == 2 + owners + 2 * faces, "complete snapshot inventory")
    records, polygons = {}, 0
    owner = None
    for line in lines[1:-1]:
        fields = line.split()
        if fields[:1] == [b"POLYGON"]:
            require(owner is not None, "polygon without preceding owner")
            polygons += 1
            continue
        require(len(fields) == cell_words[header[0]] and fields[0] == b"CELL", "complete native cell record")
        owner = fields[1].decode("ascii")
        require(owner not in records, "unique persistent endpoint owner")
        point = tuple(Fraction(number(word)) for word in fields[5:8])
        winding = tuple(map(int, fields[2:5]))
        state = CellState(point, winding, number(fields[11]), tuple(map(number, fields[12:17])),
                          number(fields[25]), tuple(map(number, fields[21:24])))
        require(state.volume > 0 and min(state.conserved[0], state.conserved[-1], state.pressure) > 0,
                "positive cell volume and material state")
        records[owner] = state
    require(len(records) == owners and polygons == 2 * faces, "complete owner and polygon inventory")
    return records, time


def axis_overlap_table(coordinates, target_n, shift=Fraction(0)):
    """Fold exact midpoint intervals, translated by shift, into periodic Cartesian target bins."""
    left = [coordinates[-1] - 1, *coordinates[:-1]]
    right = [*coordinates[1:], coordinates[0] + 1]
    result = {}
    for previous, point, following in zip(left, coordinates, right):
        lower, upper = (previous + point) / 2 + shift, (point + following) / 2 + shift
        pieces = defaultdict(Fraction)
        for index in range(math.floor(lower * target_n), math.ceil(upper * target_n)):
            a = max(lower, Fraction(index, target_n))
            b = min(upper, Fraction(index + 1, target_n))
            pieces[index % target_n] += b - a
        width = upper - lower
        require(sum(pieces.values(), Fraction(0)) == width and all(v > 0 for v in pieces.values()),
                "exact periodic product-axis overlap closure")
        result[point] = (width, pieces)
    return result


def cartesian_overlap_tables(cover, target_n, translation=(Fraction(0),) * 3):
    # The validated distinct n^3 generators exhaust the product if each
    # axis has exactly n coordinates. Squared distance separates by axis,
    # so the Voronoi cells are the products of the midpoint intervals.
    coordinates = [sorted({p[axis] for p in cover.points.values()}) for axis in range(3)]
    if not all(len(positions) == cover.n for positions in coordinates):
        return None
    return [axis_overlap_table(positions, target_n, shift) for positions, shift in zip(coordinates, translation)]


def laboratory_state(conserved, velocity):
    """Return rest-frame integrals in a frame where the rest frame moves with velocity."""
    mass, *momentum, energy = conserved
    if not any(velocity):
        return tuple(conserved)
    moved = tuple(m + mass * u for m, u in zip(momentum, velocity))
    gain = math.fsum((*(u * m for u, m in zip(velocity, momentum)), .5 * mass * math.fsum(u * u for u in velocity)))
    return (mass, *moved, energy + gain)


def project(cells, original, source_n, target_n, *, frame_velocity=(0., 0., 0.), time=0.):
    """Project cells; a rest-frame snapshot of a frame moving with frame_velocity is
    translated exactly by frame_velocity * time and Galilean-transformed back."""
    require(type(target_n) is int and target_n > 0, "positive Cartesian resolution")
    require(len(frame_velocity) == 3 and all(math.isfinite(u) for u in frame_velocity)
            and math.isfinite(time) and time >= 0, "finite rest-frame velocity and time")
    translation = tuple(Fraction(u) * Fraction(time) for u in frame_velocity)
    points = {owner: cell.point for owner, cell in cells.items()}
    windings = {owner: cell.winding for owner, cell in cells.items()}
    cover = PeriodicCover(source_n, points, original=original, winding=windings)
    axes = cartesian_overlap_tables(cover, target_n, translation)
    shape = (target_n,) * 3 + (len(CHANNELS),)
    result = np.zeros(shape, dtype=np.float64)
    compensation = np.zeros_like(result)
    occupied = defaultdict(Fraction)
    largest_volume_error = 0.0
    pieces = 0
    for owner in sorted(cells):
        cell = cells[owner]
        if axes is None:
            local, _ = cover.polygons(owner)
            global_faces = tuple(tuple(tuple(x + o + d for x, o, d in zip(p, cell.point, translation)) for p in loop)
                                 for loop in local.values())
            cell_volume = volume(global_faces)
        else:
            widths, pieces_by_axis = zip(*(axis[x] for axis, x in zip(axes, cell.point)))
            cell_volume = math.prod(widths)
        require(cell_volume > 0, "positive independently rebuilt Voronoi volume")
        error = abs(float(cell_volume) - cell.volume) / cell.volume
        require(error <= LOCAL_LIMIT, "native and independently rebuilt source cell volume")
        largest_volume_error = max(largest_volume_error, error)
        field = (*cell.magnetic, .5 * math.fsum(b * b for b in cell.magnetic))
        conserved = np.asarray(laboratory_state(cell.conserved, frame_velocity), dtype=np.float64)
        diagnostics = np.asarray((cell.pressure, *field), dtype=np.float64)
        if axes is None:
            weights = overlaps(global_faces, target_n)
        else:
            weights = {(i, j, k): a * b * c for (i, a), (j, b), (k, c) in
                       product(*(weights.items() for weights in pieces_by_axis))}
        pieces += len(weights)
        for index, v in weights.items():
            contribution = np.concatenate((float(v / cell_volume) * conserved, float(v) * diagnostics))
            # Neumaier summation retains small partial contributions even
            # when a later cell provides a much larger signed momentum.
            previous = result[index]
            combined = previous + contribution
            compensation[index] += np.where(np.abs(previous) >= np.abs(contribution),
                                            (previous - combined) + contribution, (contribution - combined) + previous)
            result[index] = combined
            occupied[index] += v
    result += compensation
    bin_volume = Fraction(1, target_n**3)
    require(len(occupied) == target_n**3 and all(v == bin_volume for v in occupied.values()),
            "exact Cartesian target coverage")
    grid = result * target_n**3
    require(np.isfinite(grid).all(), "finite projected cell means")
    moved = [laboratory_state(cell.conserved, frame_velocity) for cell in cells.values()]
    expected = [math.fsum(q[i] for q in moved) for i in range(5)]
    measured = [math.fsum(grid[..., i].flat) / target_n**3 for i in range(5)]
    error = [abs(a - b) / s for a, b, s in zip(expected, measured, initial_scales(expected))]
    require(max(error) <= BUDGET_LIMIT, "conservative material transfer with fixed input scales")
    return grid, dict(
        source_cells=len(cells), target_cells=len(occupied), positive_intersections=pieces,
        exact_source_and_target_volume=True, max_native_volume_error=largest_volume_error,
        frame_velocity=list(frame_velocity), frame_translation=[str(d) for d in translation],
        input_conserved=expected, projected_conserved=measured, normalized_conserved_error=error,
    )


REST_FRAMES = {b"fixed": (0., 0., 0.), b"rigid-rest": (.5, -.25, .125)}


def c03_origin(initial, n):
    """Return the registered origin points, fixture and rest-frame velocity of a C03 initial export."""
    lines = initial.splitlines()
    tag = lines[0].split() if lines else []
    fixtures = (b"periodic-blast-v1", b"periodic-orszag-tang-v1")
    if tag[:1] == [b"openmhd-c03-projected-initial-v1"]:
        # Only meshes at rest in the evolved frame are remapped. The frame
        # row stores the laboratory mesh velocity, then the frame shift.
        require(len(lines) == n**3 + 4 and len(tag) == 7 and tag[1] in fixtures and tag[4] in REST_FRAMES
                and int(tag[2]) == n and int(tag[3]) > 0 and int(tag[5]) == n**3 and tag[6] == b"-"
                and lines[-1] == f"END {n**3}".encode(), "same C03 projected initial mesh")
        velocity = REST_FRAMES[tag[4]]
        frame = lines[2].split()
        require(len(frame) == 7 and frame[0] == b"FRAME"
                and tuple(map(number, frame[1:4])) == velocity
                and tuple(map(number, frame[4:])) == tuple(-u for u in velocity),
                "registered rest frame of the remapped mesh")
        cells = lines[3:-1]
    else:
        require(len(lines) == n**3 + 3 and len(tag) == 5 and tag[0] == b"openmhd-c03-cartesian-initial-v1"
                and tag[1] in fixtures and int(tag[2]) == n and int(tag[3]) > 0 and int(tag[4]) == n**3
                and lines[-1] == f"END {n**3}".encode(), "same C03 initial mesh")
        velocity = REST_FRAMES[b"fixed"]
        cells = lines[2:-1]
    return c03_cell_points(cells, n), tag[1].decode("ascii"), velocity


def c03_origin_points(initial, n):
    return c03_origin(initial, n)[0]


def c03_cell_points(lines, n):
    points = {}
    for i, line in enumerate(lines):
        words = line.split()
        owner = f"{303:016x}{i:016x}"
        require(len(words) == 20 and words[:2] == [b"CELL", owner.encode()],
                "canonical C03 initial owner")
        point = tuple(Fraction(number(word)) for word in words[2:5])
        center = tuple(Fraction(2 * j + 1, 2 * n) for j in (i % n, i // n % n, i // n**2))
        require(point == center, "registered C03 initial generator")
        points[owner] = point
    return points


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("catalog", type=Path, help="generator catalog or C03 native initial output")
    parser.add_argument("source_n", type=int)
    parser.add_argument("target_n", type=int)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    snapshot, catalog = args.snapshot.read_bytes(), args.catalog.read_bytes()
    cells, time = unpack_snapshot(snapshot, args.source_n)
    velocity = (0., 0., 0.)
    if snapshot.startswith(b"C03_SNAPSHOT "):
        original, fixture, velocity = c03_origin(catalog, args.source_n)
        origin = {"c03_initial_sha256": sha(catalog), "fixture": fixture}
    else:
        original = {line.split()[1].decode("ascii"): tuple(map(Fraction, point))
                    for line, point, _ in catalog_rows(catalog, args.source_n)}
        origin = {"catalog_sha256": sha(catalog)}
    grid, report = project(cells, original, args.source_n, args.target_n, frame_velocity=velocity, time=time)
    args.output.mkdir()
    with (args.output / "grid.npz").open("xb") as stream:
        np.savez_compressed(stream, fields=grid)
    with (args.output / "remap.json").open("x") as stream:
        json.dump(dict(schema=SCHEMA, time=time, channels=CHANNELS, source_n=args.source_n,
                       target_n=args.target_n, snapshot_sha256=sha(snapshot),
                       grid_sha256=sha((args.output / "grid.npz").read_bytes()), **origin, **report),
                  stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
