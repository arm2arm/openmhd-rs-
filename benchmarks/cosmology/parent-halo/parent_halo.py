"""Mass-conserving halo correspondence on labelled periodic particle catalogues."""
import argparse
from collections import defaultdict
import csv
from dataclasses import dataclass
import json
import math
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def identifier(i):
    require(type(i) is int and 0 <= i < 2**64, f"invalid ID {i!r}")


def positive(m):
    require(type(m) in (float, int) and math.isfinite(m) and m > 0, "invalid mass or box length")


def close(a, b):
    return math.isclose(a, b, rel_tol=1e-12)


@dataclass(frozen=True)
class Particle:
    id: int
    mass: float
    xyz: tuple
    group: int
    level: str


def index(particles, length):
    positive(length)
    rows = {}
    for p in particles:
        identifier(p.id)
        positive(p.mass)
        require(p.id not in rows, f"duplicate particle {p.id}")
        require(len(p.xyz) == 3 and all(type(x) in (int, float) and 0 <= x < length for x in p.xyz),
                f"invalid coordinates for {p.id}")
        rows[p.id] = p
    require(rows, "empty catalogue")
    return rows


def distance(a, b, length):
    offsets = [abs(x-y) for x, y in zip(a, b)]
    return math.hypot(*(min(d, length-d) for d in offsets))


def geometry(weighted, length):
    """Minimum periodic bounding intervals and a centre in their shared image."""
    total = math.fsum(m for _, m in weighted)
    bounds, centre = [], []
    for k in range(3):
        values = sorted(x[k] for x, _ in weighted)
        gaps = [(b-a, b) for a, b in zip(values, values[1:])]
        gaps.append((length-values[-1]+values[0], values[0]))
        _, start = min(gaps, key=lambda g: (-g[0], g[1]))
        offsets = [(x[k]-start) % length for x, _ in weighted]
        width = max(offsets)
        c = math.fsum(dx*m for dx, (_, m) in zip(offsets, weighted))/total
        centre.append((start+c) % length)
        bounds.append(dict(start=start, width=width, wraps=values[0] < start))
    return dict(centre=centre, bounds=bounds, volume=math.prod(b["width"] for b in bounds),
                wide=any(b["width"] >= length/2 for b in bounds))


def composition(rows, members, uniform):
    mass = math.fsum(rows[i].mass for i in members)
    result = dict(count=len(members), mass=mass, coarse=None)
    if not uniform:
        low = [i for i in members if rows[i].level == "coarse"]
        subtotal = math.fsum(rows[i].mass for i in low)
        result["coarse"] = dict(count=len(low), mass=subtotal,
                                count_fraction=len(low)/len(members) if members else None,
                                mass_fraction=subtotal/mass if mass else None)
    return result


class Catalogue:
    def __init__(self, particles, length, cutoff):
        self.rows = index(particles, length)
        require(type(cutoff) is int and cutoff > 0, "invalid group cutoff")
        self.length = length
        levels = {p.level for p in self.rows.values()}
        self.uniform = levels == {"uniform"}
        require(self.uniform or levels <= {"coarse", "fine"}, "mixed or invalid resolution labels")
        grouped = defaultdict(list)
        for i in sorted(self.rows):
            group = self.rows[i].group
            identifier(group)
            grouped[group].append(i)
        self.members = {v[0]: v for v in grouped.values()}
        self.owner = {i: k for k, members in self.members.items() for i in members}
        self.mass = {k: math.fsum(self.rows[i].mass for i in members) for k, members in self.members.items()}
        self.retained = {k for k, members in self.members.items() if len(members) >= cutoff}

    def halo(self, k):
        members = self.members[k]
        extent = geometry([(self.rows[i].xyz, self.rows[i].mass) for i in members], self.length)
        radial = sorted((distance(self.rows[i].xyz, extent["centre"], self.length), i) for i in members)
        # Binary search with a compensated mass sum at each trial boundary.
        lo, hi = 0, len(radial)-1
        while lo < hi:
            mid = (lo+hi)//2
            if math.fsum(self.rows[i].mass for _, i in radial[:mid+1]) >= .9*self.mass[k]:
                hi = mid
            else:
                lo = mid+1
        return dict(leader=k, fof=composition(self.rows, members, self.uniform),
                    retained=k in self.retained, r90=radial[lo][0], **extent)

    def catalogue(self):
        return [self.halo(k) for k in sorted(self.retained)]


class Mapping:
    """Sparse particle transfer table. Both marginal masses must be known."""
    def __init__(self, parent, child, transfers):
        require(parent.length == child.length, "different periodic boxes")
        self.parent, self.child = parent, child
        self.origin = defaultdict(dict)
        out = defaultdict(list)
        links = defaultdict(list)
        for i, j, m in transfers:
            identifier(i)
            identifier(j)
            positive(m)
            require(i in parent.rows and j in child.rows, "unknown particle in map")
            require(i not in self.origin[j], "duplicate transfer")
            self.origin[j][i] = m
            out[i].append(m)
            a, b = parent.owner[i], child.owner[j]
            if a in parent.retained or b in child.retained:
                links[a, b].append(m)
        for i, row in parent.rows.items():
            require(i in out and close(math.fsum(out[i]), row.mass), f"incomplete parent {i}")
        for j, row in child.rows.items():
            require(j in self.origin and close(math.fsum(self.origin[j].values()), row.mass),
                    f"incomplete child {j}")
        forward, reverse = defaultdict(list), defaultdict(list)
        for (a, b), values in links.items():
            overlap = math.fsum(values)
            if a in parent.retained:
                forward[a].append((b, overlap))
            if b in child.retained:
                reverse[b].append((a, overlap))
        self.forward = rankings(parent, child, forward)
        self.reverse = rankings(child, parent, reverse)
        for side, other in [(self.forward, self.reverse), (self.reverse, self.forward)]:
            for k, row in side.items():
                inverse = other.get(row["best"])
                row["reciprocal"] = inverse is not None and inverse["best"] == k
                row["unique_reciprocal"] = (row["reciprocal"] and row["ties"] == 1
                                             and inverse["ties"] == 1)

    def initial(self, rows):
        start = index(rows, self.parent.length)
        require(start.keys() == self.parent.rows.keys()
                and all(close(p.mass, self.parent.rows[i].mass) for i, p in start.items()),
                "initial IDs or masses changed")
        self.start = start

    def trace(self, ids, child):
        weights = defaultdict(list)
        for i in ids:
            if child:
                for source, m in self.origin[i].items():
                    weights[source].append(m)
            else:
                weights[i].append(self.parent.rows[i].mass)
        contributions = [(i, math.fsum(weights[i])) for i in sorted(weights)]
        points = [(self.start[i].xyz, m) for i, m in contributions]
        total = math.fsum(m for _, m in contributions)
        cat = self.child if child else self.parent
        require(close(total, math.fsum(cat.rows[i].mass for i in ids)), "trace lost mass")
        return dict(initial=contributions, mass=total, **geometry(points, cat.length)) if points else None

    def aperture(self, cat, halo, radius, child):
        centre = halo["centre"]
        distances = [(i, distance(centre, row.xyz, cat.length)) for i, row in cat.rows.items()]
        spheres = []
        for factor in (.5, 1., 2.):
            members = [i for i, d in distances if d <= factor*radius]
            spheres.append(dict(radius=factor*radius, **composition(cat.rows, members, cat.uniform)))
        return dict(halo=halo, spheres=spheres,
                    fof_trace=self.trace(cat.members[halo["leader"]], child),
                    outer_trace=self.trace(members, child))

    def target(self, k):
        require(hasattr(self, "start") and k in self.forward, "missing initial state or unretained target")
        a = self.parent.halo(k)
        b = self.child.halo(self.forward[k]["best"])
        return dict(parent=self.aperture(self.parent, a, a["r90"], False),
                    child=self.aperture(self.child, b, a["r90"], True),
                    offset=distance(a["centre"], b["centre"], self.parent.length),
                    match=self.forward[k])


def rankings(source, other, links):
    output = {}
    for a in sorted(source.retained):
        order = sorted(links[a], key=lambda v: (-v[1], v[0]))
        require(close(math.fsum(m for _, m in order), source.mass[a]), "incomplete group overlap")
        first, shared = order[0]
        second = order[1][1] if len(order) > 1 else 0.
        candidates = []
        for b, m in order:
            candidates.append(dict(leader=b, retained=b in other.retained, shared=m,
                                   source_fraction=m/source.mass[a], target_fraction=m/other.mass[b],
                                   lost=max(0., source.mass[a]-m), gained=max(0., other.mass[b]-m)))
        output[a] = dict(best=first, ties=sum(close(shared, m) for _, m in order),
                         second=second, gap=shared-second, candidates=candidates,
                         dominated=[b for b, m in order if b in other.retained and 2*m > other.mass[b]])
    return output


def csv_rows(path, header):
    with path.open(newline="", encoding="ascii") as stream:
        rows = csv.reader(stream, strict=True)
        columns = header.split(",")
        require(next(rows, None) == columns, f"invalid header {path}")
        for i, row in enumerate(rows, 2):
            require(len(row) == len(columns), f"invalid columns {path}:{i}")
            yield row


def particles(path, initial=False):
    for row in csv_rows(path, "id,mass,x,y,z" + ("" if initial else ",group,level")):
        yield Particle(int(row[0]), float(row[1]), tuple(map(float, row[2:5])),
                       0 if initial else int(row[5]), "uniform" if initial else row[6])


def transfers(path):
    for a, b, m in csv_rows(path, "parent,child,mass"):
        yield int(a), int(b), float(m)


def compare(parent, child, initial, mapping, targets):
    match = Mapping(parent, child, mapping)
    match.initial(initial)
    require(targets and len(set(targets)) == len(targets), "missing or repeated targets")
    return dict(parent=parent.catalogue(), child=child.catalogue(),
                forward=match.forward, reverse=match.reverse,
                targets=[match.target(k) for k in targets])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("parent", "child", "initial", "mapping"):
        cli.add_argument(name, type=Path)
    cli.add_argument("--box", type=float, required=True)
    cli.add_argument("--cutoff", type=int, default=64)
    cli.add_argument("--targets", type=int, nargs="+", required=True)
    args = cli.parse_args()
    try:
        result = compare(Catalogue(particles(args.parent), args.box, args.cutoff),
                         Catalogue(particles(args.child), args.box, args.cutoff),
                         particles(args.initial, initial=True), transfers(args.mapping), args.targets)
        print(json.dumps(dict(box=args.box, cutoff=args.cutoff, **result), sort_keys=True, allow_nan=False))
    except (ValueError, ArithmeticError, csv.Error, OSError) as exc:
        cli.error(str(exc))
