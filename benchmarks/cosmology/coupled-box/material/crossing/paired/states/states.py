"""Check one pair of ideal-gas states against both observed flank boxes."""
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
JUMP = HERE.parents[1]/"jump"
if (JUMP/"entropy_jump.py").is_file():
    sys.path.insert(0, str(JUMP))
from entropy_jump import check, interval, require

GAMMA = 5/3
TOL = 1e-12
LIMIT, DEPTH = 8192, 48
KEYS = ("rho", "p", "k", "q")


def factors(t):
    """Logs of compression, pressure, entropy and squared speed factors."""
    require(math.isfinite(t) and t > 0, "positive pressure jump")
    s = math.expm1(t)
    log_r = math.log1p(3*s/(5+s))
    return log_r, t, t-GAMMA*log_r, math.log(3.)+2*math.log(s)-math.log(5+4*s)


def intersect(a, b):
    return max(a[0], b[0]), min(a[1], b[1])


def eliminate(x, strips):
    """Project the intersection of y bounds onto x, then reconstruct a point."""
    lo, hi = x
    for slope, lower, _ in strips:
        for other, _, upper in strips:
            scale, rhs = slope-other, upper-lower
            if scale > 0:
                hi = min(hi, rhs/scale)
            elif scale < 0:
                lo = max(lo, rhs/scale)
            elif rhs < 0:
                return None
    if hi < lo:
        return None
    x = (lo+hi)/2
    low = max(a+s*x for s, a, _ in strips)
    high = min(b+s*x for s, _, b in strips)
    return x, (low+high)/2


def ranges(flanks):
    require(set(flanks) == {"upstream", "downstream"}, "flank sides")
    def read(side):
        data = flanks[side]
        require(set(data) == set(KEYS), "flank components")
        return {k: interval(data[k], signed=k == "q") for k in KEYS}
    u, d = read("upstream"), read("downstream")
    velocity = interval((d["q"][0]-u["q"][1], d["q"][1]-u["q"][0]))
    pressure = interval((d["p"][0]/u["p"][1], d["p"][1]/u["p"][0]))
    require(pressure[0] > 1, "unseparated pressure")
    def logs(v):
        return [tuple(map(math.log, v[k])) for k in KEYS[:3]]
    return (u, d), (logs(u), logs(d), tuple(2*math.log(v) for v in velocity)), tuple(map(math.log, pressure))


def enclosure(data, a, b, pad):
    """Relax all constraints outwards for the entire log-pressure interval."""
    up, down, velocity = data
    low, high = factors(a), factors(b)
    def shift(pair, i):
        return pair[0]-high[i], pair[1]-low[i]
    def padded(pair):
        return pair[0]-pad, pair[1]+pad
    x, y, z = [padded(intersect(u, shift(d, i))) for i, (u, d) in enumerate(zip(up, down))]
    speed = padded(shift(velocity, 3))
    return eliminate(x, ((0., *y), (1., *speed), (GAMMA, *z)))


def witness(boxes, point, t):
    """Rebuild the primitive variables and verify the shock directly, outside log space."""
    if point is None:
        return None
    u, d = boxes
    rho, p = map(math.exp, point)
    s = math.expm1(t)
    ratio = 1+3*s/(5+s)
    rd, pd = rho*ratio, p*(1+s)
    if not rd > rho or not pd > p:
        return None
    speed = s*math.sqrt(3*p/((5+4*s)*rho))
    q1, q2 = intersect(u["q"], (d["q"][0]-speed, d["q"][1]-speed))
    qu = (q1+q2)/2
    def state(r, pressure, q):
        return dict(rho=r, p=pressure, k=pressure/r**GAMMA, q=q)
    one, two = state(rho, p, qu), state(rd, pd, qu+speed)
    def err(a, b):
        return abs(a-b)/max(abs(a), abs(b)) if a != b else 0.
    residuals = [err(rd/rho, (4*pd+p)/(pd+4*p)),
                 err((two["q"]-one["q"])**2, (pd-p)*(1/rho-1/rd)),
                 err(two["k"]/one["k"], (pd/p)/(rd/rho)**GAMMA)]
    for values, bounds in ((one, u), (two, d)):
        for key in KEYS:
            x = values[key]
            lo, hi = bounds[key]
            require(math.isfinite(x), "nonfinite witness")
            residuals.append(max(0., lo-x, x-hi)/(speed if key == "q" else x))
    if not all(math.isfinite(v) and v <= TOL for v in residuals):
        return None
    return dict(upstream=one, downstream=two, max_residual=max(residuals))


def solve(flanks, *, limit=LIMIT, depth=DEPTH):
    require(type(limit) is int and 0 < limit <= LIMIT and type(depth) is int and 0 <= depth <= DEPTH,
            "search budget")
    boxes, data, (lo, hi) = ranges(flanks)
    def try_point(t):
        return witness(boxes, enclosure(data, t, t, 1e-14), t)
    def result(status, nodes, sample=None):
        return dict(status=status, nodes=nodes, witness=sample)
    for t in (lo, hi):
        sample = try_point(t)
        if sample:
            return result("witness", 0, sample)
    stack, nodes = [(lo, hi, 0)], 0
    unresolved = False
    while stack:
        if nodes >= limit:
            return result("undecided", nodes)
        a, b, level = stack.pop()
        nodes += 1
        if enclosure(data, a, b, TOL) is None:
            continue
        mid = (a+b)/2
        sample = try_point(mid)
        if sample:
            return result("witness", nodes, sample)
        if level == depth or mid in (a, b):
            unresolved = True
        else:
            stack.extend(((mid, b, level+1), (a, mid, level+1)))
    return result("undecided" if unresolved else "excluded", nodes)


def assess(site):
    first = site["reason"]
    require(first in ("insufficient_cells", "no_drop", "no_separated_flanks",
                      "incompatible_jump", "possible"), "unknown original decision")
    if first in ("possible", "incompatible_jump"):
        earlier = check(site)
        if first == "possible":
            first = earlier["status"]
            require(first in ("entropy_disjoint", "overlap"), "changed density decision")
    require(site.get("joint", first) == first, "changed joint result")
    item = solve(site["flanks"]) if first == "overlap" else dict(status=first, nodes=0, witness=None)
    return dict(item, prior=first)
