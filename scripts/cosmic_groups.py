#!/usr/bin/env python3
"""Measure stellar and total masses of periodic dark matter groups in a C3 MPI snapshot."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
import json
from math import fsum, isfinite
from pathlib import Path
from struct import pack, unpack_from
import sys


def require(ok, label):
    if not ok:
        raise ValueError(label)


def point(mass, xyz, width):
    require(isfinite(mass) and mass > 0 and len(xyz) == 3 and
            all(0 <= x < width for x in xyz), "invalid mass or position")
    return mass, xyz


def snapshot(raw):
    """Check page addresses, digests and physical rows without rebuilding a Voronoi mesh."""
    key = sha256(raw[:2016]).digest()
    require(len(raw) >= 2048 and key == raw[2016:2048], "header digest")
    cursor = 0

    def take(fmt):
        nonlocal cursor
        row = unpack_from("<"+fmt, raw, cursor)
        cursor += 8*len(row)
        require(all(isfinite(q) for q in row if isinstance(q, float)), "header number")
        return row

    magic, = take("8s")
    require(magic in (b"C3part01", b"C3part02", b"C3part03"), "MPI source format")
    wind = magic == b"C3part03"
    mode = take("Q")[0] if wind else None
    eta, depth = take("2d")
    if mode is None:
        mode = 2 if magic == b"C3part02" else int(eta != 0)
    require((mode == 0 and eta == depth == 0) or
            (mode in (1, 2) and eta > 0 and depth.is_integer() and 0 <= depth <= 16),
            "clock")
    sink = raw[cursor:cursor+8] == b"C3k08v01"
    if sink:
        _, seed_a, radius, anchor = take("8s2dQ")
    if wind:
        require(take("8s2d")[0] == b"C3wind01", "wind model")
    else:
        require(take("8s")[0] == b"C3star01", "thermal model")
    h = take("13d2Q")[9]
    cursor += 32  # draw seed
    writers, gas, dark, stars = take("4Q")
    state = take("11d")
    a, first, width = state[0], state[1], state[5]
    motion, steps, _ = take("3Q")
    take("17d")  # last budget
    total = take("17d")
    require(0 < first <= a <= 1 and (steps == 0) == (a == first) and motion in (0, 1, 2, 3)
            and h > 0 and width > 0 and gas and dark and writers, "box settings")
    bodies = {"dark": [], "gas": [], "stars": [], "bh": []}
    if sink:
        active, = take("Q")
        require(first < seed_a <= 1 and radius > 0 and anchor < dark and active == int(a >= seed_a),
                "seed state")
        if active:
            orbit = take("9d")
            bodies["bh"].append(point(orbit[6], orbit[:3], width))
        take("16d")  # sample and two sink budgets
    if wind:
        take("Q6d")
    require(not any(raw[cursor:2016]), "padding")
    cursor = 2048
    require((gas*(120 if wind else 112)+dark*56+stars*112) <= len(raw)-cursor,
            "truncated tables")

    def pages(lo, hi, size):
        nonlocal cursor
        for start in range(lo, hi, 256):
            count = min(hi-start, 256)
            stop = cursor+count*size
            digest = sha256(key+pack("<Q", cursor)+raw[cursor:stop]).digest()
            require(digest == raw[stop:stop+32], f"page digest at {cursor}")
            for j in range(count):
                yield start+j, cursor+j*size
            cursor = stop+32

    # Writers may outnumber rows. Enumerate only nonempty ranges, in file order.
    def blocks(count):
        n = min(count, writers)
        for j in range(n):
            yield count*j//n, count*(j+1)//n

    for lo, hi in blocks((gas+1023)//1024):
        for _, pos in pages(lo*1024, min(gas, hi*1024), 120 if wind else 112):
            x, y, z, mass = unpack_from("<4d", raw, pos)
            bodies["gas"].append(point(mass, (x, y, z), width))
    for lo, hi in blocks(dark):
        for _, pos in pages(lo, hi, 56):
            mass, x, y, z = unpack_from("<4d", raw, pos)
            bodies["dark"].append(point(mass, (x, y, z), width))
    stellar = [None]*stars
    for rank in range(min(writers, stars)):
        for j, pos in pages(0, 1+(stars-1-rank)//writers, 112):
            row = unpack_from("<3Q11d", raw, pos)
            i = rank+j*writers
            require(row[0] == gas+dark+i and row[1] < gas and 0 < row[2] <= steps
                    and first < row[3] <= a and 0 < row[4] <= total[0], "stellar identity or epoch")
            stellar[i] = point(row[5], row[8:11], width)
    require(cursor == len(raw), "trailing bytes")
    bodies["stars"] = stellar
    return dict(a=a, box_mpc_h=width, h=h, ranks=writers, steps=steps), bodies


class Neighbors:
    """Sparse periodic cells wider than the link. Ties use the native dark row."""

    def __init__(self, dark, width):
        count = len(dark)
        require(count and isfinite(width) and width > 0, "box with dark matter required")
        root = count**(1/3)
        side = round(root) if round(root)**3 == count else root
        self.link = 0.2*width/side
        require(0 < self.link**2 < float("inf"), "link range")
        self.n = int(width/self.link)-1
        self.width = width
        self.cells = defaultdict(list)
        self.dark = dark
        parent = list(range(count))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for i, (mass, pos) in enumerate(dark):
            point(mass, pos, width)
            for _, j in self.near(pos):
                a, b = find(i), find(j)
                if a != b:
                    parent[max(a, b)] = min(a, b)
            self.cells[self.cell(pos)].append(i)
        self.labels = [find(i) for i in range(count)]

    def cell(self, pos):
        return tuple(min(int(x/self.width*self.n), self.n-1) for x in pos)

    def near(self, pos):
        axes = [((k-1) % self.n, k, (k+1) % self.n) for k in self.cell(pos)]
        width = self.width
        for key in product(*axes):
            for i in self.cells.get(key, ()):
                x, y, z = self.dark[i][1]
                dx, dy, dz = abs(pos[0]-x), abs(pos[1]-y), abs(pos[2]-z)
                r2 = min(dx, width-dx)**2+min(dy, width-dy)**2+min(dz, width-dz)**2
                if r2 <= self.link**2:
                    yield r2, i


def catalogue(bodies, width, minimum=64):
    """Mass units follow the checkpoint. No baryonic component can join two dark groups."""
    require(isinstance(minimum, int) and minimum > 0, "positive group cut")
    require(set(bodies) == {"dark", "gas", "stars", "bh"}, "species")
    index = Neighbors(bodies["dark"], width)
    sizes = Counter(index.labels)
    retained = sorted(k for k, n in sizes.items() if n >= minimum)
    bins = {key: {s: [] for s in bodies} for key in [*retained, "unresolved", "outside"]}
    for name, rows in bodies.items():
        for i, (mass, pos) in enumerate(rows):
            if name == "dark":
                owner = i
            else:
                point(mass, pos, width)
                _, owner = min(index.near(pos), default=(None, None))
            if owner is None:
                key = "outside"
            else:
                leader = index.labels[owner]
                key = leader if sizes[leader] >= minimum else "unresolved"
            bins[key][name].append(mass)

    def inventory(species):
        mass = {s: fsum(values) for s, values in species.items()}
        total = fsum(mass.values())
        return dict(count={s: len(values) for s, values in species.items()},
                    mass=mass, total=total, stellar_fraction=mass["stars"]/total if total else None)

    all_rows = inventory({s: [m for m, _ in rows] for s, rows in bodies.items()})
    rows = {k: inventory(v) for k, v in bins.items()}
    for name in bodies:
        summed = fsum(row["mass"][name] for row in rows.values())
        require(sum(row["count"][name] for row in rows.values()) == all_rows["count"][name]
                and abs(summed-all_rows["mass"][name]) <= 1.e-14*all_rows["mass"][name],
                "allocation "+name)
    return dict(link_mpc_h=index.link, min_dark=minimum, largest_dark_group=max(sizes.values()),
                retained_dark=sum(sizes[k] for k in retained), all_rows=all_rows,
                unresolved=rows["unresolved"], outside=rows["outside"],
                groups=[dict(leader_dark_row=k, **rows[k]) for k in retained])


def measure(raw, minimum=64):
    meta, bodies = snapshot(raw)
    scale = 1.e10/meta["h"]
    for name, rows in bodies.items():
        bodies[name] = [(mass*scale, pos) for mass, pos in rows]
    return dict(**meta, mass_unit="Msun", sha256=sha256(raw).hexdigest(),
                **catalogue(bodies, meta["box_mpc_h"], minimum))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--min-dark", type=int, default=64)
    args = parser.parse_args()
    try:
        report = measure(args.checkpoint.read_bytes(), args.min_dark)
        print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    except (OSError, OverflowError, ValueError) as error:
        sys.exit(f"invalid source catalogue ({error})")
