"""Combine registered observer exports. Row joins occur only along a C3 trajectory."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
from math import ceil, dist, fsum
from pathlib import Path

from cosmic_groups import require
from observe import LARGER, distance2, in_sphere
from records import ANCHORS, ENDPOINTS, PARENTS, WIDTH, check


def cuts(mass32, mass64):
    check("dyadic mass ratio", mass32, 8*mass64)
    require(min(mass32, mass64) > 0, "positive mass")
    values = [Fraction(m) for m in (mass32, mass64)]
    floors = [n*m for n, m in zip((64, 512), values)]
    return {str(side): dict(native=64, nominal=n, strict=ceil(max(floors)/m),
                            nominal_floor_msun_h=float(f)*1e10)
            for side, n, m, f in zip((32, 64), (64, 512), values, floors)}


def eligibility(group, limits):
    rows = len(group["members"])
    return {k: dict(required=limit, selected=rows >= limit,
                    groups=sum(count for size, count in group["component_sizes"] if size >= limit))
            for k, limit in limits.items() if k != "nominal_floor_msun_h"}


def continuity(first, last):
    require(first["side"] == last["side"] and first["a"] == .2 and last["a"] == .205
            and first["dark_masses_sha256"] == last["dark_masses_sha256"], "wrong trajectory")
    start, end = (set(r["group"]["members"]) for r in (first, last))
    common = len(start & end)
    # The reader enforces one dark mass in the two catalogues.
    return dict(common=common, lost=sorted(start-end), gained=sorted(end-start),
                fraction_of_start=common/len(start), fraction_of_end=common/len(end),
                reciprocal_majority=2*common > max(len(start), len(end)))


def nearest(x, rows, link):
    ds, i, lead = min((distance2(x, y), i, lead) for i, lead, y in rows)
    # Independent exhaustive image check, no wrapped differences.
    images = [tuple(a+b for a, b in zip(x, shift))
              for shift in product((-WIDTH, 0., WIDTH), repeat=3)]
    d, j = min((min(dist(y, image) for image in images), row) for row, _, y in rows)
    error = abs(d - ds**.5)
    require(error <= 1e-12 and i == j and (ds <= link*link) == (d <= link),
            "periodic image disagreement")
    return (i, lead, ds**.5, error) if ds <= link*link else (None, None, None, error)


def allocate(left, right, cap):
    require(left["side"] != right["side"] and left["a"] == right["a"], "wrong spatial pair")
    a, b = left["field"], right["field"]
    require(a["centre"] == b["centre"] and b["radius"] > cap > 0., "search radius")
    positions = {i: x for i, _, x in a["dark"]}
    require(len(positions) == len(a["dark"]), "duplicate source")
    group = right["group"]
    target = {i for i, label, _ in b["dark"] if label == group["leader"]}
    require(target == set(group["members"]), "partial target")
    require(len(b["dark"]) == len(set(r[0] for r in b["dark"])), "duplicate target")
    members = left["group"]["members"]
    counts = dict(selected=0, other=0, missing=0)
    hits, destinations = Counter(), Counter()
    residual = 0.
    distances = []
    for i in members:
        x = positions[i]
        require(in_sphere(x, b["centre"], b["radius"]-cap), "uncovered query")
        j, label, d, error = nearest(x, b["dark"], cap)
        residual = max(error, residual)
        if j is None:
            counts["missing"] += 1
        else:
            destinations[label] += 1
            if j in target:
                hits[j] += 1
                counts["selected"] += 1
                distances.append(d)
            else:
                counts["other"] += 1
    mass = {k: left["dm"]*n for k, n in counts.items()}
    require(sum(counts.values()) == len(members), "spatial partition")
    check("partition mass", fsum(mass.values()), left["group"]["inventory"]["mass"]["dark"])
    return dict(count=counts, mass=mass, fraction=counts["selected"]/len(members),
                majority=2*counts["selected"] > len(members), distinct_selected=len(hits),
                max_selected_load=max(hits.values(), default=0), nearest_components=sorted(destinations.items()),
                max_selected_distance=max(distances, default=None), max_image_error=residual)


def compare(states):
    for (side, epoch), r in states.items():
        opening = epoch == "start"
        require(r["sha256"] == (PARENTS if opening else ENDPOINTS)[side] and r["side"] == side
                and r["anchor"] == ANCHORS[side] and r["a"] == (.2 if opening else .205),
                "case identity")
    limits = cuts(*(states[side, "start"]["dm"] for side in (32, 64)))
    tracks = {str(n): continuity(states[n, "start"], states[n, "end"]) for n in (32, 64)}
    snapshots = {}
    for epoch in ("start", "end"):
        lo, hi = (states[n, epoch] for n in (32, 64))
        cross = {}
        for label, link in (("primary", LARGER/2), ("wider", LARGER)):
            to64 = allocate(lo, hi, link)
            to32 = allocate(hi, lo, link)
            cross[label] = dict(cap_mpc_h=link, to32=to32, to64=to64,
                                reciprocal_majority=to32["majority"] and to64["majority"])
        samples = {}
        for r in (lo, hi):
            group = r["group"]
            key = str(r["side"])
            samples[key] = dict(eligibility=eligibility(group, limits[key]),
                                leader=group["leader"], component=group["inventory"],
                                fixed_aperture=r["aperture"], carriers=r["tracer_hosts"],
                                whole=r["whole"])
        snapshots[epoch] = dict(a=lo["a"], samples=samples, cross=cross,
                                separation_mpc_h=distance2(lo["position"], hi["position"])**.5)
    return dict(cuts=limits, within_resolution=tracks, snapshots=snapshots)


if __name__ == "__main__":
    states = {}
    hashes = {}
    for side, epoch in product((32, 64), ("start", "end")):
        path = Path(f"{epoch}-{side}.json")
        body = path.read_bytes()
        hashes[path.name] = sha256(body).hexdigest()
        states[side, epoch] = json.loads(body)
    print(json.dumps(dict(inputs=hashes, **compare(states)), allow_nan=False, sort_keys=True, indent=2))
