"""Measure the stored face moments at one actual S20 operator-construction stage."""

import argparse
import gzip
import hashlib
import itertools
import json
from fractions import Fraction as F
from pathlib import Path

from review_contact_path import (
    AXES,
    GRID,
    Lines,
    cross,
    dot,
    minus,
    plus,
    reference,
    require,
    rounded,
    sqrt_bounds,
    verify as verify_contact,
    word_number,
)
from review_exchange_path import Trajectory, original_bodies

CHECKS = (
    "polygon_rates",
    "operator_mesh",
    "quadratic_fits",
    "shared_face_curl",
    "moving_shared_face_curl",
)


def triangle_moments(vertices):
    """Return the exact centroid and surface-average central second moment."""
    require(
        len(vertices) == 3 and all(len(p) == 3 for p in vertices), "triangle vertices"
    )
    center = tuple(sum((p[k] for p in vertices), F(0)) / 3 for k in AXES)
    offsets = [minus(p, center) for p in vertices]
    # Uniform barycentric coordinates: E[l_i*l_j]=(1+delta_ij)/12.
    cov = tuple(
        tuple(sum(d[i] * d[j] for d in offsets) / 12 for j in AXES) for i in AXES
    )
    return center, cov


def covariance_checks(cov, normal):
    """Reproduce the binary64 decisions in SharedFaceCurl3::from_metrics."""
    scale = max(abs(x) for row in cov for x in row)
    if scale == 0:
        return {"failed": ["zero scale"], "scale": 0.0}
    a = [[float(x) / float(scale) for x in row] for row in cov]
    n = tuple(map(float, normal))
    normal_residual = max(
        abs((row[0] * n[0] + row[1] * n[1]) + row[2] * n[2]) for row in a
    )
    diagonal = min(a[i][i] for i in AXES)
    symmetry = max(abs(a[i][j] - a[j][i]) for i in AXES for j in AXES)
    minor = min(a[i][i] * a[j][j] - a[i][j] * a[i][j] for i in AXES for j in AXES)
    failed = [
        name
        for name, rejected in (
            ("normal", normal_residual > 1e-9),
            ("diagonal", diagonal < -1e-12),
            ("symmetry", symmetry > 1e-12),
            ("minor", minor < -1e-12),
        )
        if rejected
    ]
    return dict(
        failed=failed,
        scale=float(scale),
        normal_residual=normal_residual,
        minimum_scaled_diagonal=diagonal,
        maximum_asymmetry=symmetry,
        minimum_scaled_minor=minor,
    )


def measure_triangle(positions, points, area, normal, offset, cov, polygon):
    require(len(polygon) == len(points) == 3, "positive D-E triangle")
    center, exact = triangle_moments(points)
    size = max(abs(x) for row in exact for x in row)
    require(size > 0, "positive exact triangle covariance")
    delta = max(abs(cov[i][j] - exact[i][j]) for i in AXES for j in AXES)
    owner, peer = positions[3:5]
    direction = minus(peer, owner)
    direction_norm = sqrt_bounds(dot(direction, direction))
    av = cross(minus(points[1], points[0]), minus(points[2], points[0]))
    area_norm = sqrt_bounds(dot(av, av) / 4)
    world = [plus(owner, p) for p in polygon]
    require(
        dot(cross(minus(world[1], world[0]), minus(world[2], world[0])), direction) > 0,
        "ordered polygon faces out from D",
    )
    corner = min(
        max(abs(x - y) for p, q in zip(world, permutation) for x, y in zip(p, q))
        for permutation in itertools.permutations(points)
    )
    return dict(
        relative_covariance_error=float(delta / size),
        relative_area_error_bound=float(max(abs(area / a - 1) for a in area_norm)),
        centroid_max_error=float(max(map(abs, minus(plus(owner, offset), center)))),
        normal_max_error_bound=float(
            max(
                abs(x - d / l)
                for x, d in zip(normal, direction)
                for l in direction_norm
            )
        ),
        corner_max_error=float(corner),
        exact_covariance=[[str(x) for x in row] for row in exact],
        stored_covariance=[[str(x) for x in row] for row in cov],
        covariance_checks=covariance_checks(cov, normal),
    )


def archived_triangle_moments(vertices, area):
    """Replay the pre-repair unit-box, single-fan triangle operation order."""
    a, b, c = (tuple(map(float, p)) for p in vertices)
    w = float(area)
    centroid = tuple((w * ((a[i] + b[i]) + c[i]) / 3.0) / w for i in AXES)
    shift = [minus(p, centroid) for p in (a, b, c)]
    z = tuple((shift[0][i] + shift[1][i]) + shift[2][i] for i in AXES)
    cov = []
    for i in AXES:
        row = []
        for j in AXES:
            t = [p[i] * p[j] for p in shift]
            diagonal = (t[0] + t[1]) + t[2]
            row.append(F((w * (diagonal + z[i] * z[j]) / 12.0) / w))
        cov.append(row)
    return tuple(map(F, centroid)), cov


def measure_archived_contact(literal, certificate, raw, previous):
    require(
        verify_contact(literal, raw) == previous and previous["passed"] is True,
        "earlier independently verified contact stream",
    )
    path = Trajectory(json.loads(literal), certificate)
    ticks = {r["tag"] for r in previous["stages"] if r["positive"]}
    require(len(ticks) == 3, "three positive interior contacts")
    measured = {}
    tick = None
    rows = iter(row.split() for row in raw.decode("ascii").splitlines())
    for row in rows:
        if row[0] == "NODE":
            tick = int(row[1])
        if row[:2] != ["METRIC", path.ids[3]] or tick not in ticks:
            continue
        require(
            len(row) == 7 and row[2] == "3" and tick not in measured,
            "canonical triangle metric",
        )
        area = word_number(row[3])
        normal = tuple(map(word_number, row[4:7]))
        vertices = []
        for _ in AXES:
            fields = next(rows)
            require(
                len(fields) == 4 and fields[0] == "P", "original left-relative vertex"
            )
            vertices.append(tuple(map(word_number, fields[1:])))
        cloud = list(path.start)
        cloud[4] = path.rounded_site(rounded(path.dt * F(tick, GRID)))
        exact = reference(cloud, True)
        center, cov = archived_triangle_moments(vertices, area)
        measured[tick] = measure_triangle(
            cloud, exact, area, normal, center, cov, vertices
        )
    require(set(measured) == ticks, "all three original positive contacts replayed")
    return {str(k): v for k, v in sorted(measured.items())}


def measure(path, tick, raw, observed):
    lines = Lines(raw)
    head = lines.row("INSPECT")
    require(
        len(head) == 7
        and list(map(int, head[1:4])) == [20, tick, 69]
        and 0 <= tick <= GRID,
        "original clock/owner count",
    )
    dt, elapsed, absolute = map(word_number, head[4:])
    require(
        dt == path.dt and elapsed == absolute == rounded(dt * F(tick, GRID)),
        "materialized physical time",
    )
    points = list(path.start)
    points[4] = path.rounded_site(elapsed)
    for identity, point in zip(path.ids, points):
        r = lines.row("SITE")
        require(
            len(r) == 8
            and r[1] == identity
            and r[2:5] == ["0"] * 3
            and tuple(map(word_number, r[5:])) == point,
            "original rounded site and winding",
        )
    row = lines.row("GEOMETRY")
    require(
        len(row) == 3 and row[1] == "69" and 1 <= int(row[2]) <= 10000, "full geometry"
    )
    count = int(row[2])
    expected = reference(points, True)
    pair = (path.ids[3], path.ids[4], 0, 0, 0)
    seen = set()
    failures = []
    triangle = None
    for _ in range(count):
        row = lines.row("METRIC")
        lo, hi = row[1:3]
        key = (lo, hi, *map(int, row[3:6]))
        size = int(row[6])
        require(
            lo in path.ids
            and hi in path.ids
            and lo <= hi
            and key not in seen
            and 3 <= size <= 256
            and len(row) == 23 + 3 * size,
            "canonical face key and polygon",
        )
        seen.add(key)
        area, *n = map(word_number, row[7:11])
        require(
            area > 0 and abs(dot(n, n) - 1) <= F(2, 10**10), "positive oriented metric"
        )
        offset = tuple(map(word_number, row[11:14]))
        cov = [tuple(map(word_number, row[k : k + 3])) for k in (14, 17, 20)]
        check = covariance_checks(cov, n)
        if check["failed"]:
            failures.append(dict(face=key, area=float(area), **check))
        if key == pair:
            corners = [
                tuple(map(word_number, row[k : k + 3])) for k in range(23, len(row), 3)
            ]
            triangle = measure_triangle(points, expected, area, n, offset, cov, corners)
    require(
        bool(expected) == (triangle is not None), "independent all-owner DE presence"
    )
    completed = []
    for s in lines.rows:
        r = s.split()
        require(len(r) == 2 and r[0] == "CHECK", "operator check stream")
        completed.append(r[1])
    require(
        completed == list(CHECKS[: len(completed)])
        and completed == observed["completed"]
        and observed["faces"] == count
        and observed["tick"] == tick
        and (
            (
                completed == list(CHECKS)
                and observed["returncode"] == 0
                and observed["stderr"] == ""
            )
            or (
                len(completed) < len(CHECKS)
                and observed["returncode"] != 0
                and observed["stderr"]
            )
        ),
        "actual native operator outcome",
    )
    if "shared_face_curl" in completed:
        require(
            not failures,
            "native shared-face acceptance disagrees with its tensor guards",
        )
    return dict(
        tick=tick,
        faces=count,
        native_completed=completed,
        native_stderr=observed["stderr"],
        covariance_guard_failures=failures,
        de_triangle=triangle,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--archived-contact", action="store_true")
    args = parser.parse_args()
    root = args.directory
    origins = json.loads((root / "origins.json").read_bytes())
    literal, cert, _, _, originals = original_bodies(root)
    raw = gzip.decompress((root / "native.gz").read_bytes())
    outcome = (root / "observation.json").read_bytes()
    require(
        origins["original_inputs"] == originals
        and hashlib.sha256(raw).hexdigest() == origins["stream"]
        and hashlib.sha256(outcome).hexdigest() == origins["observation"],
        "acquired input bytes",
    )
    observed = json.loads(outcome)
    if args.archived_contact:
        rows = measure_archived_contact(
            (root / "literal.json").read_bytes(), cert, raw, observed
        )
        schema = "m2c-archived-contact-moment-replay-v1"
    else:
        require(
            observed["uuid"] == origins["native_uuid"]
            and observed["stream"] == origins["stream"],
            "native workflow linkage",
        )
        rows = measure(Trajectory(literal, cert), origins["tick"], raw, observed)
        schema = "m2c-event-stage-moment-diagnostic-v1"
    args.output.write_text(
        json.dumps(
            dict(schema=schema, origins=origins, measurements=rows),
            sort_keys=True,
            indent=2,
            allow_nan=False,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
