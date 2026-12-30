"""One snapshot, with a second implementation of periodic dark connectivity."""
from collections import Counter, defaultdict, deque
from hashlib import sha256
from itertools import product
import json
from math import floor, fsum
from pathlib import Path
from struct import pack
import sys

from cosmic_groups import Neighbors, require
from records import ANCHORS, PARENTS, WIDTH, check, decode

FIELD = 4.0
LARGER = .2*WIDTH/32


def distance2(x, y):
    delta = (a-b for a, b in zip(x, y))
    return fsum((d - WIDTH*round(d/WIDTH))**2 for d in delta)


class Grid:
    """Full sparse bins and breadth-first search, separate from the streaming union-find."""
    def __init__(self, rows, link):
        self.rows = rows
        self.link = link
        self.divisions = max(3, floor(WIDTH/link)-2)
        require(WIDTH/self.divisions > link > 0, "search support")
        self.bins = defaultdict(list)
        for i, (_, position) in enumerate(rows):
            self.bins[self.cell(position)].append(i)

    def cell(self, x):
        return tuple(floor(t*self.divisions/WIDTH) % self.divisions for t in x)

    def near(self, position):
        n = self.divisions
        axes = [((k+1) % n, k, (k-1) % n) for k in self.cell(position)]
        for cell in product(*axes):
            for i in self.bins.get(cell, ()):
                d = distance2(position, self.rows[i][1])
                if d <= self.link**2:
                    yield d, i

    def labels(self):
        labels = [-1]*len(self.rows)
        for start in range(len(self.rows)):
            if labels[start] >= 0:
                continue
            labels[start] = start
            queue = deque([start])
            while queue:
                current = queue.popleft()
                for _, other in self.near(self.rows[current][1]):
                    if labels[other] < 0:
                        labels[other] = start
                        queue.append(other)
        return labels


def component(dark, anchor, index, grid):
    labels = grid.labels()
    require(labels == index.labels, "connectivity disagrees")
    lead = labels[anchor]
    members = [i for i, lab in enumerate(labels) if lab == lead]
    histogram = Counter(Counter(labels).values())
    require(sum(size*n for size, n in histogram.items()) == len(dark), "component partition")
    digest = sha256()
    for i in labels:
        digest.update(pack("<Q", i))
    return dict(leader=lead, members=members, native_eligible=len(members) >= 64,
                component_sizes=sorted(histogram.items()), label_sha256=digest.hexdigest())


def in_sphere(position, centre, radius):
    return distance2(position, centre) <= radius**2


def inventory(rows):
    gas = rows["gas"]
    dense = [r for r in gas if r[2] > 1.]
    mass = {k: fsum(r[0] for r in values) for k, values in rows.items()}
    return dict(count={k: len(v) for k, v in rows.items()}, mass=mass,
                gas_effective=mass["gas"]**2/fsum(r[0]**2 for r in gas) if gas else 0.,
                peak_density_ratio=max((r[2] for r in gas), default=None),
                dense_count=len(dense), dense_mass=fsum(r[0] for r in dense))


def assign(bodies, index, grid, lead):
    chosen = {"dark": [r for r, k in zip(bodies["dark"], index.labels) if k == lead]}
    tracers = {}
    sizes = Counter(index.labels)
    for name in ("gas", "stars", "bh"):
        chosen[name] = []
        if name != "gas":
            tracers[name] = []
        for i, row in enumerate(bodies[name]):
            _, pick = min(grid.near(row[1]), default=(None, None))
            _, ref = min(index.near(row[1]), default=(None, None))
            require(pick == ref, "nearest dark row differs")
            owner = None if pick is None else index.labels[pick]
            if owner == lead:
                chosen[name].append(row)
            if name != "gas":
                tracers[name].append(dict(row=i, mass=row[0], position=row[1], nearest=pick,
                                          leader=owner, group_size=sizes[owner]))
    return inventory(chosen), tracers


def registered_start(side, bodies, info, selected, members, target, recorded):
    anchor = ANCHORS[side]
    centre = target["position"]
    dark = bodies["dark"]
    require(target["a"] == recorded["a"] == info["a"] == .2
            and target["parent"] == PARENTS[64] and target["anchor"] == ANCHORS[64]
            and recorded["low"]["sha256"] == PARENTS[32], "registered anchor")
    if side == 64:
        require(list(dark[anchor][1]) == centre and members == target["dark_members"]
                and selected["count"] == target["host"]["count"]
                and selected["dense_count"] == target["host"]["dense_count"], "target membership")
        for key, value in selected["mass"].items():
            check("target "+key, value, target["host"]["mass"][key])
        check("dense mass", selected["dense_mass"], target["host"]["dense_mass"])
    else:
        d2, row = min((distance2(x, centre), i) for i, (_, x) in enumerate(dark))
        ref = recorded["low"]["nearest"][0]
        require(row == anchor == ref["dark_row"] and list(dark[row][1]) == ref["position_mpc_h"],
                "nearest opening row")
        check("anchor distance", d2**.5, ref["distance_mpc_h"])


def observe(raw, side, opening, cases, target, recorded):
    bodies, info = decode(raw, side, opening, cases)
    dark, centre = bodies["dark"], target["position"]
    anchor = ANCHORS[side]
    index = Neighbors(dark, WIDTH)
    grid = Grid(dark, .2*WIDTH/side)
    require(grid.link == index.link, "link")
    group = component(dark, anchor, index, grid)
    selected, tracers = assign(bodies, index, grid, group["leader"])
    if opening:
        registered_start(side, bodies, info, selected, group["members"], target, recorded)
    radius = .245/info["a"]
    aperture = {k: [r for r in values if in_sphere(r[1], centre, radius)]
                for k, values in bodies.items()}
    # A complete covering field lets another job repeat the nearest-neighbour
    # search across the two resolutions without transferring the full box.
    rows = [[i, index.labels[i], xyz] for i, (_, xyz) in enumerate(dark)
            if in_sphere(xyz, centre, FIELD)]
    require(all(in_sphere(dark[i][1], centre, FIELD-LARGER) for i in group["members"]),
            "aperture insufficient for cross search")
    info.update(anchor=anchor, position=dark[anchor][1], link_mpc_h=grid.link,
                field=dict(centre=centre, radius=FIELD, dark=rows),
                group=dict(**group, inventory=selected), tracer_hosts=tracers,
                aperture=dict(radius_mpc_h=radius, inventory=inventory(aperture)),
                whole=inventory(bodies))
    return info


if __name__ == "__main__":
    def read(name):
        return json.loads(Path(name+".json").read_bytes())
    side, epoch = sys.argv[1:]
    require(epoch in ("start", "end"), "unknown epoch")
    result = observe(Path("box.bin").read_bytes(), int(side), epoch == "start",
                     read("cases"), read("z4"), read("nearest"))
    print(json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False))
