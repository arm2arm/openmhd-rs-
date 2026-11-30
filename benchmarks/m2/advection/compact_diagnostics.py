"""Magnetic transport errors and periodic level-set diagnostics for the F02 crossing."""

import math

import numpy as np

if __package__:
    from .compact_field import AMPLITUDE, point, profile
else:
    from compact_field import AMPLITUDE, point, profile


REGIONS = {"outside": 0, "interior": 1, "axis": 2, "surface": 3}


def centroid_fields(positions, time, kind):
    """Keep an explicit region at every point, including both singular tube sets."""
    positions = np.asarray(positions)
    if positions.ndim != 2 or positions.shape[1] != 3:
        raise ValueError("expected three centroid coordinates")
    a = np.empty_like(positions, dtype=np.float64)
    b = np.empty_like(a)
    region = np.empty(len(a), dtype=np.uint8)
    for i, position in enumerate(positions):
        coords = tuple(x.item() if isinstance(x, np.generic) else x for x in position)
        sample = point(coords, time, kind)
        a[i] = sample["a"]
        b[i] = np.nan if sample["b"] is None else sample["b"]
        region[i] = REGIONS[sample["region"]]
    return a, b, region


def magnetic_error(magnetic, lo, hi, volumes):
    """Enclose the volume-weighted L1 norm of the vector error from component intervals."""
    if (
        magnetic.shape != lo.shape
        or lo.shape != hi.shape
        or lo.shape != (len(volumes), 3)
        or not all(np.isfinite(a).all() for a in (magnetic, lo, hi, volumes))
        or (volumes <= 0).any()
        or (lo > hi).any()
    ):
        raise ValueError("invalid magnetic error intervals or volumes")
    near = np.maximum(0, np.maximum(lo - magnetic, magnetic - hi))
    far = np.maximum(abs(magnetic - lo), abs(magnetic - hi))
    volume = math.fsum(volumes)

    def average(x):
        return math.fsum(volumes * np.linalg.norm(x, axis=1)) / volume

    # The subtractions use the actual binary64 inputs. Euclidean norms contain
    # three products; fsum avoids an N-dependent ordinary summation bound.
    lower, upper = average(near), average(far)
    pad = (
        64
        * np.finfo(float).eps
        * (average(np.maximum(abs(magnetic), np.maximum(abs(lo), abs(hi)))) + upper)
    )
    if not all(map(math.isfinite, (lower, upper, pad))):
        raise ValueError("nonfinite magnetic error norm")
    return [max(0.0, math.nextafter(lower - pad, -math.inf)), math.nextafter(upper + pad, math.inf)]


def validate_faces(n, left, right, images):
    if (
        left.ndim != 1
        or right.shape != left.shape
        or not len(left)
        or images.shape != (len(left), 3)
        or any(a.dtype.kind not in "iu" for a in (left, right))
        or images.dtype.kind != "i"
        or np.any((left < 0) | (left >= n) | (right < 0) | (right >= n))
    ):
        raise ValueError("invalid periodic face endpoints or image words")
    # Canonicalize both orientations solely for checking edge multiplicity.
    first = images[np.arange(len(left)), np.argmax(images != 0, axis=1)]
    if np.any((left == right) & (first == 0)):
        raise ValueError("zero-image self face")
    swap = (left > right) | ((left == right) & (first < 0))
    key = np.column_stack(
        (np.minimum(left, right), np.maximum(left, right), np.where(swap[:, None], -images, images))
    )
    if len(np.unique(key, axis=0)) != len(left):
        raise ValueError("duplicate periodic edge")


def level_set(potential, volumes, faces, axis, threshold):
    """Components of A·e above half the continuum peak and their torus winding rank."""
    mask = (potential @ axis) > threshold
    left, right, images = faces
    nbr = {}
    for index in np.flatnonzero(mask[left] & mask[right]):
        i, j = int(left[index]), int(right[index])
        image = tuple(map(int, images[index]))
        nbr.setdefault(i, []).append((j, image))
        nbr.setdefault(j, []).append((i, tuple(-x for x in image)))
    seen = {}
    components = []
    for start in np.flatnonzero(mask):
        start = int(start)
        if start in seen:
            continue
        seen[start] = (0, 0, 0)
        stack = [start]
        cells = []
        wraps = [False] * 3
        first = None
        normal = None
        rank = 0
        while stack:
            i = stack.pop()
            cells.append(i)
            for j, image in nbr.get(i, ()):
                dest = tuple(x + y for x, y in zip(seen[i], image))
                if j not in seen:
                    seen[j] = dest
                    stack.append(j)
                    continue
                w = tuple(a - b for a, b in zip(dest, seen[j]))
                if not any(w):
                    continue
                wraps = [old or k != 0 for old, k in zip(wraps, w)]
                if rank == 0:
                    first = w
                    rank = 1
                elif rank == 1:
                    x, y, z = first
                    u, v, t = w
                    candidate = (y * t - z * v, z * u - x * t, x * v - y * u)
                    if any(candidate):
                        normal = candidate
                        rank = 2
                elif rank == 2 and sum(x * y for x, y in zip(normal, w)) != 0:
                    rank = 3
        components.append(
            dict(
                first_cell=start,
                cells=len(cells),
                volume=math.fsum(volumes[i] for i in cells),
                winding_rank=rank,
                winding_axes=wraps,
            )
        )
    return dict(cells=int(mask.sum()), components=components)


def field_statistics(a, b, volumes, faces, kind):
    radius, axis, _ = profile(kind)
    direction = np.asarray(axis, dtype=float) / np.linalg.norm(axis)
    projection = a @ direction
    threshold = float(AMPLITUDE * (1 if kind == "sphere" else radius) / 2)
    return dict(
        magnetic_energy=math.fsum(volumes * np.einsum("ij,ij->i", b, b)) / 2,
        magnetic_component_min=b.min(axis=0).tolist(),
        magnetic_component_max=b.max(axis=0).tolist(),
        maximum_magnetic_magnitude=float(np.max(np.linalg.norm(b, axis=1))),
        potential_projection_min=float(projection.min()),
        potential_projection_max=float(projection.max()),
        maximum_transverse_potential=float(
            np.max(np.linalg.norm(a - projection[:, None] * direction, axis=1))
        ),
        threshold=threshold,
        level_set=level_set(a, volumes, faces, direction, threshold),
    )


def ladder_trend(intervals, kind):
    profile(kind)
    if len(intervals) != 3 or any(
        len(row) != 2 or not all(map(math.isfinite, row)) or not 0 <= row[0] <= row[1]
        for row in intervals
    ):
        raise ValueError("three finite ordered nonnegative L1 error intervals required")
    decreases = [fine[1] < coarse[0] for coarse, fine in zip(intervals, intervals[1:])]
    lo, hi = intervals[0], intervals[-1]

    def order(a, b, direction):
        if a <= 0 or b <= 0:
            return None
        # Round the ratio, log and division in the conservative direction.
        ratio = math.nextafter(a / b, direction)
        if ratio <= 0 or not math.isfinite(ratio):
            return None
        return math.nextafter(math.log2(ratio) / 2, direction)

    orders = [order(lo[0], hi[1], -math.inf), order(lo[1], hi[0], math.inf)]
    passed = orders[0] is not None and orders[0] >= 1.8 if kind == "sphere" else all(decreases)
    return dict(adjacent_errors_strictly_decrease=decreases, order_interval=orders, passed=passed)


def measure(data, kind):
    """Reconstruct both endpoint statistics from the saved native arrays and reference bands."""
    radius, axis, _ = profile(kind)
    direction = np.asarray(axis, dtype=float) / np.linalg.norm(axis)
    threshold = float(AMPLITUDE * (1 if kind == "sphere" else radius) / 2)

    def faces(prefix):
        graph = tuple(data[prefix + "_face_" + name] for name in ("left", "right", "image"))
        validate_faces(len(data["volumes"]), *graph)
        return graph

    initial_faces, final_faces = faces("initial"), faces("final")
    b, a, v = data["magnetic"], data["potential"], data["volumes"]
    b0, a0, v0 = data["initial_discrete_b"], data["initial_a"], data["initial_volumes"]
    actual = field_statistics(a, b, v, final_faces, kind)
    actual0 = field_statistics(a0, b0, v0, initial_faces, kind)

    def mean(field, vol):
        return [math.fsum(vol * field[:, i]) / math.fsum(vol) for i in range(3)]

    amp_error = np.linalg.norm(a - data["point_reference_a"], axis=1)
    regions = {k: int(np.count_nonzero(data["point_region"] == i)) for k, i in REGIONS.items()}
    initial_regions = {
        k: int(np.count_nonzero(data["initial_point_region"] == i)) for k, i in REGIONS.items()
    }
    div = data["dimensional_divergence"]
    return dict(
        initial=actual0,
        final=actual,
        physical_target_level_set=level_set(
            data["point_reference_a"], v, final_faces, direction, threshold
        ),
        magnetic_l1=magnetic_error(
            b, data["volume_reference_lower"], data["volume_reference_upper"], v
        ),
        potential_l1=math.fsum(v * amp_error) / math.fsum(v),
        max_discrete_a_change=float(np.max(abs(a - a0))),
        max_discrete_b_change=float(np.max(abs(b - b0))),
        initial_mean_b=mean(b0, v0),
        final_mean_b=mean(b, v),
        final_divergence_rms={
            name: math.sqrt(math.fsum(v * div[:, i] ** 2) / math.fsum(v))
            for i, name in enumerate(("cell_ls", "face_mean", "face_limited"))
        },
        initial_point_region_counts=initial_regions,
        final_point_region_counts=regions,
    )
