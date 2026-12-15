"""Two separated transient Delaunay flips on one irregular 128-cell mesh."""
import argparse
from fractions import Fraction as F
import hashlib
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from review_contact_path import minus, plus, require
from review_single_moving_site import clipped_components, isolate, nearby
from s20_area import two_contact_area
from s20_reference import encode, exact, payload, scale, word, ZERO


def literal():
    # Keep the original binary64 site words before applying each translation.
    base = payload(28, 0, (0, 1, 2), True)
    second = payload(28, 1, (1, 0, 2), True)
    sites = []
    for offset, core in ((-1, base), (1, second)):
        for row in core["sites"][:5]:
            position = [word(exact(x) + F(offset, 4)) for x in row["position"]]
            sites.append(dict(row, id=f"{1:016x}{len(sites)+1:016x}", position=position))
    sites.extend(base["sites"][5:])
    # All three displacements are deterministic, nonzero dyadic fractions.
    for i, centre in enumerate(base["sites"][5:59]):
        bits = hashlib.sha256(f"two-contact-{i}".encode()).digest()
        position = [word(exact(x) + F((1 if b < 128 else -1)*(128 + b % 128), 8192))
                    for x, b in zip(centre["position"], bits[:3])]
        sites.append(dict(centre, id=f"{1:016x}{200+i:016x}", position=position))
    return dict(schema="m2c-two-contact-v1", sites=sites,
                **{k: base[k] for k in ("trajectory", "units", "anchor", "width", "t0",
                                         "dt", "periodic", "field_parameters")})


def arguments(data):
    fields = data["field_parameters"]
    names = ("gamma", "p", "rho0", "rho_x", "rho_y", "rho_z", "potential_amplitude",
             "vx", "vy", "vz", "bx", "by", "bz")
    rows = ["domain periodic 0 0 0 1 1 1"]
    for site in data["sites"]:
        x, v = ([repr(float(exact(q))) for q in site[k]] for k in ("position", "velocity"))
        rows.append(" ".join(["cell", site["id"], *x, "0", "0", "0", *v, "0"]))
    return [fields[k] for k in names] + [data["dt"], "\n".join(rows) + "\n"]


def separate_paths(data):
    sites = data["sites"]
    positions = {a["id"].encode(): tuple(map(exact, a["position"])) for a in sites}
    speeds = {a["id"].encode(): tuple(map(exact, a["velocity"])) for a in sites}
    require(len(sites) == len(positions) == len(set(positions.values())) == 128
            and all(a["winding"] == [0, 0, 0] for a in sites), "128 unique primary generators")
    dt = exact(data["dt"])
    paths = {owner: (positions[owner], scale(v, dt)) for owner, v in speeds.items() if v != ZERO}
    fixed = {owner: p for owner, p in positions.items() if owner not in paths}
    centres = set(product((F(1, 8), F(3, 8), F(5, 8), F(7, 8)), repeat=3))
    require(len(paths) == 2 and centres.issubset(fixed.values()), "stationary quarter-grid cover")
    require(all(0 < x < 1 for p in positions.values() for x in p), "primary sites")
    for start, displacement in paths.values():
        travel = sum(map(abs, displacement))
        require(0 < travel < 1 and (1-travel)**2 > F(3, 4)
                and all(0 < x < 1 for x in plus(start, displacement)), "unique moving image")
    (a, v), (b, w) = paths.values()
    require(nearby(minus(a, b), minus(v, w)) is None, "direct contact between moving generators")
    return fixed, paths


def components(data):
    fixed, paths = separate_paths(data)
    return clipped_components(fixed, paths), fixed, paths


def key(data, index):
    lo, hi = data["sites"][5*index+3:5*index+5]
    return lo["id"].encode(), hi["id"].encode(), (0, 0, 0)


def reference(data):
    require(data == literal(), "registered positions and physical inputs")
    derived, _, _ = components(data)
    times, areas = [], []
    for i in range(2):
        group = data["sites"]
        if i:
            group = group[5:10] + group[:5] + group[10:]
        area = two_contact_area(dict(data, sites=group))
        require(F(area["relative_interval_width"]) <= F(1, 1000)
                and F(area["root_relative_upper"]) <= F(1, 10000), "area enclosure")
        spans = derived[key(data, i)][0][0]
        require(len(spans) == 1, "unique target contact")
        lo, hi, starts, ends = spans[0]
        left, right = isolate(lo, 96), isolate(hi, 96)
        require(not starts and not ends and 0 < left[0] <= left[1] < right[0] <= right[1] < 1,
                "transient positive face")
        times.append([list(map(str, left)), list(map(str, right))])
        areas.append(area)
    require(F(times[0][1][1]) < F(times[1][0][0]), "distinct time intervals")
    return dict(faces=len(derived), components=sum(len(v[0][0]) for v in derived.values()),
                transient_bounds=times, areas=areas, input_sha256=hashlib.sha256(encode(data)).hexdigest())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    args.out.mkdir(exist_ok=False)
    data = literal()
    for name, result in (("literal", data), ("arguments", arguments(data)), ("reference", reference(data))):
        (args.out / (name+".json")).write_bytes(encode(result))
    print(result["faces"], "faces,", result["components"], "components and two disjoint transients")
