"""Reconstruct the paired compression law from measured layer widths."""
import math
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1]
if (BASE/"refine/refine.py").is_file():
    sys.path.insert(0, str(BASE/"refine"))
import refine as r

m, require = r.m, r.require
ALPHA = m.GAMMA-1


def pair(before, after, d):
    """Use dimensional strain weights, independently of the scaled Rust formula."""
    require(len(before) == len(after) == 2 and math.isfinite(d) and d > 0, "pair shape or drift")
    for u, v in zip(before, after):
        require(u.m == v.m and all(math.isfinite(x) and x > 0 for x in
                                   (u.m, u.h, v.h, u.internal)), "invalid paired layer")
    h0, h1, mass = [math.fsum(values) for values in
                    ([u.h for u in before], [v.h for v in after], [u.m for u in before])]
    s = [u.h-v.h for u, v in zip(before, after)]
    compression = max(0., math.fsum(s))
    ratio = (h1/h0)**(-ALPHA)
    pressure = 2*ratio/(1+ratio)*2*mass/(h0+h1)*(compression/d)**2
    work = pressure*compression
    target = ALPHA*(h1/mass)**ALPHA*work
    additions = [0., 0.]
    if compression:
        strain = [2*max(0., x)/(u.h+v.h) for x, u, v in zip(s, before, after)]
        denominator = math.fsum((v.h/v.m)**ALPHA*x*c for v, x, c in zip(after, s, strain))
        require(math.isfinite(denominator) and denominator > 0, "invalid strain weights")
        additions = [target/ALPHA/denominator*c for c in strain]
    extra = [x*p for x, p in zip(s, additions)]
    check = ALPHA*math.fsum((v.h/v.m)**ALPHA*c for v, c in zip(after, extra))
    require(all(math.isfinite(x) and x >= 0 for x in (*additions, *extra, target, work))
            and abs(check-target) <= 1e-10*max(mass*m.K0, target), "paired entropy allocation")
    return additions, dict(source=target, excess=math.fsum(extra), parent=work,
                           mixed=int(min(s) < 0 < max(s)),
                           suppressed=sum(x > 0 for x in s) if not compression else 0)


def states(old, new):
    """Use independent position differences in the frozen-source comparison too."""
    def layers(row):
        widths = m.widths([u.x for u in row.gas])
        return [u._replace(h=h) for u, h in zip(row.gas, widths)]
    return layers(old), layers(new)


def stress(before, after, d, *, live):
    require(before and len(before) == len(after) and len(before) % 2 == 0, "unpaired layer")
    terms, records, worst = [], [], 0.
    for i in range(0, len(before), 2):
        a, b = before[i:i+2], after[i:i+2]
        additions, row = pair(a, b, d)
        if live:
            # Infer K from energy, width and mass. The regular boundary audit
            # also checks pressure, stored K and both density representations.
            def k(u):
                return ALPHA*u.internal*(u.h/u.m)**ALPHA/u.m
            delta = math.fsum(v.m*(k(v)-k(u)) for u, v in zip(a, b))
            scale = math.fsum(u.m for u in a)*max(m.K0, k(b[0]), k(b[1]))
            error = abs(delta-row["source"])/scale
            require(error <= 1e-10, "measured paired entropy")
            worst = max(worst, error)
            for u, v, p in zip(a, b, additions):
                ratio = (u.h/v.h)**ALPHA
                excess = p*(u.h-v.h)
                heat = excess*(1+ratio)/(2*ratio)
                gain = excess/(ratio*u.internal)
                terms.append((m.pressure_star(u, v)+p, heat, excess, gain))
        records.append(row)
    summary = {k: math.fsum(row[k] for row in records) for k in ("source", "excess", "parent")}
    summary.update({k: sum(row[k] for row in records) for k in ("mixed", "suppressed")})
    return terms, dict(summary, max_identity_error=worst)


class Observer:
    def __init__(self):
        self.rows = []

    def __call__(self, before, after, d):
        terms, row = stress(before, after, d, live=True)
        self.rows.append(row)
        return terms


def windows(end):
    require(end in r.ENDS, "endpoint")
    return [(lo, min(2*end, hi)) for lo, hi in ((0, 196), (196, 197), (197, 384), (288, 384))
            if lo < min(2*end, hi)]


def change(series, lo, hi):
    require(0 <= lo < hi < len(series), "entropy interval")
    a, b = series[lo].gas, series[hi].gas
    require(len(a) == len(b) and all(u.m == v.m for u, v in zip(a, b)), "entropy labels")
    return math.fsum(v.m*(v.entropy-u.entropy) for u, v in zip(a, b))/(m.GAS*m.K0)


def decompose(a, b, c, coarse=None):
    values = dict(native=a, frozen_pair=b, live_pair=c)
    changes = dict(direct_support=b-a, live_response=c-b)
    if coarse is not None:
        changes["remaining"] = coarse-c
        values["coarse"] = coarse
    target = (c if coarse is None else coarse)-a
    error = math.fsum(changes.values())-target
    require(all(map(math.isfinite, values.values()))
            and abs(error) <= 1e-10*max(1., *map(abs, values.values())), "signed response closure")
    return dict(values=values, changes=changes, target=target, error=error)


def response(native, live, observed, coarse, clock, end):
    require(clock in r.CLOCKS and len(native) == len(live) == len(observed)+1 == end*clock//192+1,
            "source trajectory length")
    frozen = []
    for j, (a, v) in enumerate(zip(native, native[1:]), 1):
        d = m.factors(j, clock)[3]
        frozen.append(stress(*states(a, v), d, live=False)[1])
    out = {}
    for lo, hi in windows(end):
        start, stop = lo*(clock//384), hi*(clock//384)
        actual = observed[start:stop]
        def source(rows):
            return math.fsum(row["source"] for row in rows)/(m.GAS*m.K0)
        a = change(native, start, stop)
        b = source(frozen[start:stop])
        c = change(live, start, stop)
        expected = source(actual)
        require(abs(c-expected) <= 1e-10*max(1., abs(c), abs(expected)), "integrated entropy")
        summary = decompose(a, b, c, change(coarse, lo, hi) if clock == 384 else None)
        summary.update(live_entropy_error=c-expected,
                       live_excess=math.fsum(row["excess"] for row in actual),
                       parent_work=math.fsum(row["parent"] for row in actual),
                       excess_minus_parent=math.fsum(row["excess"]-row["parent"] for row in actual),
                       mixed_pairs=sum(row["mixed"] for row in actual),
                       suppressed_layers=sum(row["suppressed"] for row in actual),
                       max_identity_error=max(row["max_identity_error"] for row in actual))
        out[f"{lo}-{hi}"] = summary
    return out
