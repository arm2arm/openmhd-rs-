"""Enclose instantaneous surface and centroid MHD fluxes on the three E0 triangle snapshots."""

from fractions import Fraction as F

from s20_flux_interval import CHANNELS, Arithmetic, Fields, ceil_ratio
from s20_reference import exact, need, oracle


def lattice_triangles(order):
    need(type(order) is int and order > 0, "positive triangle subdivision count")
    for i in range(order):
        for j in range(order - i):
            yield (i, j), (i + 1, j), (i, j + 1)
            if i + j + 1 < order:
                yield (i + 1, j), (i + 1, j + 1), (i, j + 1)


def spatial_bounds(a, vertices, order, evaluate):
    """Enclose triangle averages using equal-area barycentric triangles."""
    need(
        len(vertices) == 3 and all(len(v) == 3 for v in vertices),
        "three Cartesian triangle vertices",
    )
    points = {}
    for i in range(order + 1):
        for j in range(order + 1 - i):
            weights = (order - i - j, i, j)
            points[i, j] = tuple(
                a.divide_int(
                    (
                        sum(w * v[k][0] for w, v in zip(weights, vertices)),
                        sum(w * v[k][1] for w, v in zip(weights, vertices)),
                    ),
                    order,
                )
                for k in range(3)
            )
    surface = [a.zero for _ in CHANNELS]
    absolute = [a.zero for _ in CHANNELS]
    count = 0
    for keys in lattice_triangles(order):
        hull = tuple(
            (min(points[k][j][0] for k in keys), max(points[k][j][1] for k in keys))
            for j in range(3)
        )
        value = evaluate(hull)
        need(len(value) == len(CHANNELS), "all physical flux channels")
        for i, interval in enumerate(value):
            surface[i] = a.add(surface[i], interval)
            absolute[i] = a.add(absolute[i], a.abs(interval))
        count += 1
    need(count == order * order, "triangle covers its full parent")
    return [a.divide_int(x, count) for x in surface], [
        a.divide_int(x, count) for x in absolute
    ]


def sample(a, literal, polygon, orders=(8, 12, 16)):
    need(
        orders
        and all(type(n) is int for n in orders)
        and list(orders) == sorted(set(orders)),
        "ordered triangle refinements",
    )
    fields = Fields(a, literal["field_parameters"])
    s = a.bounds(*map(F, polygon["time_s"]))
    h = a.bounds(exact(literal["dt"]))
    t = a.add(a.bounds(exact(literal["t0"])), a.mul(h, s))
    positions = [
        tuple(a.bounds(exact(x)) for x in row["position"])
        for row in literal["sites"][3:5]
    ]
    velocities = [
        tuple(a.bounds(exact(x)) for x in row["velocity"])
        for row in literal["sites"][3:5]
    ]
    need(velocities[0] == (a.zero,) * 3, "stationary owner D")
    site = tuple(
        a.add(x, a.mul(a.mul(h, s), v)) for x, v in zip(positions[1], velocities[1])
    )
    disp = tuple(a.sub(e, d) for e, d in zip(site, positions[0]))
    norm2 = a.sum(a.square(x) for x in disp)
    need(norm2[0] > 0, "strict DE site separation")
    low_squared, high_squared = a.fractions(norm2)
    lo = a.fraction_sqrt(low_squared)[0]
    hi = a.fraction_sqrt(high_squared)[1]
    need(lo > 0, "resolved displacement norm")
    area = a.bounds(*map(F, polygon["area"]))
    need(area[0] > 0, "positive physical face")
    factor = (area[0] * a.unit // hi, ceil_ratio(area[1] * a.unit, lo))
    vertices = [tuple(a.bounds(*map(F, p)) for p in v) for v in polygon["vertices"]]
    centroid = tuple(a.divide_int(a.sum(v[j] for v in vertices), 3) for j in range(3))
    phases = fields.phases(centroid, t)

    def evaluate(x):
        return fields.flux(x, t, disp, site, velocities[1], phases)

    cent = evaluate(centroid)
    common = None

    def convert(intervals):
        return [a.mul(factor, x) for x in intervals]

    def encode(row):
        return {k: [str(x) for x in a.fractions(v)] for k, v in zip(CHANNELS, row)}

    levels = []
    for order in orders:
        surface, absolute = spatial_bounds(a, vertices, order, evaluate)
        if common is not None:
            surface = [a.intersection(x, y) for x, y in zip(surface, common[0])]
            absolute = [a.intersection(x, y) for x, y in zip(absolute, common[1])]
        common = surface, absolute
        # The exact absolute net cannot exceed the surface absolute integral.
        net_abs = [a.abs(q) for q in surface]
        for n, v in zip(net_abs, absolute):
            need(n[0] <= v[1], "spatial cancellation bounds")
        levels.append(
            {
                "order": order,
                "tiles": order**2,
                "signed_surface_rate": encode(convert(surface)),
                "absolute_net_surface_rate": encode(convert(net_abs)),
                "surface_absolute_rate": encode(convert(absolute)),
            }
        )
    return {
        "event_fraction": polygon["fraction_of_event"],
        "normalized_time": polygon["time_s"],
        "area": polygon["area"],
        "centroid_rate": encode(convert(cent)),
        "absolute_centroid_rate": encode(convert([a.abs(v) for v in cent])),
        "levels": levels,
    }


def snapshots(literal, certificate, digits=80):
    need(
        literal["periodic"]
        and exact(literal["t0"]) == 0
        and certificate == oracle(literal),
        "original periodic path and independently clipped triangle",
    )
    need(
        [F(p["fraction_of_event"]) for p in certificate["quantile_polygons"]]
        == [F(1, 4), F(1, 2), F(3, 4)],
        "original interior times",
    )
    a = Arithmetic(digits)
    return {
        "schema": "s20-instantaneous-surface-flux-v1",
        "channels": list(CHANNELS),
        "decimal_digits": digits,
        "fractional_bits": a.bits,
        "pair": certificate["pair"],
        "image": certificate["image"],
        "owner": "D-to-E",
        "literal_sha256": certificate["payload_sha256"],
        "records": [sample(a, literal, p) for p in certificate["quantile_polygons"]],
    }
