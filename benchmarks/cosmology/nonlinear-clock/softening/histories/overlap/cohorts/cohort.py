"""Equal-mass fixed-cohort differences. Also usable on scalar synthetic data."""
import math
from statistics import median


def require(ok, message):
    if not ok:
        raise ValueError(message)


def image(x):
    return x - 100.*((x + 50.)//100.)


def contrasts(states, periodic):
    """Apply the same clock algebra to scalars and NumPy arrays."""
    def delta(a, b):
        return image(a-b) if periodic else a-b

    c, f, l, j = (states[k] for k in ("coarse", "fine", "local", "joint"))
    result = dict(pm=delta(f, c), local=delta(l, c), pm_tight=delta(j, l),
                  local_fine=delta(j, f), joint=delta(j, c))
    result["interaction"] = delta(result["local_fine"], result["local"])
    alternate = delta(result["pm_tight"], result["pm"])
    if "s123" in states:
        for key in ("coarse", "fine", "local", "joint", "s62"):
            result[key+"_error"] = delta(states[key], states["s123"])
    return result, delta(result["interaction"], alternate)


def moment(rows):
    """Return vector mean, its norm, and within-cohort and total RMS."""
    n = len(rows)
    require(n > 0, "empty cohort")
    mean = [math.fsum(col)/n for col in zip(*rows, strict=True)]
    require(len(mean) == 3, "three components required")
    x, y, z = mean
    bulk = math.hypot(*mean)
    internal = math.sqrt(math.fsum((a-x)**2+(b-y)**2+(c-z)**2 for a, b, c in rows)/n)
    total = math.sqrt(math.fsum(a*a+b*b+c*c for a, b, c in rows)/n)
    require(math.isfinite(total) and math.isclose(math.hypot(bulk, internal), total, rel_tol=1e-14),
            "bulk decomposition")
    return dict(n=n, mean=mean, bulk=bulk, internal=internal, total=total)


def describe(groups, selected, control):
    """Pool within-object squared norms and rank objects without size weighting."""
    require(selected and control and set(selected).isdisjoint(control)
            and all(len(set(ids)) == len(ids) for ids in (selected, control)), "invalid samples")

    def summarize(keys, field):
        n = sum(groups[k]["n"] for k in keys)
        return dict(n=n, objects=len(keys), median=median(groups[k][field] for k in keys),
                    rms=math.sqrt(math.fsum(groups[k]["n"]*groups[k][field]**2 for k in keys)/n))

    result = {}
    for field in ("bulk", "internal", "total"):
        s, c = summarize(selected, field), summarize(control, field)
        ranks = {k: sum(groups[j][field] < groups[k][field] for j in control)/len(control)
                 for k in selected}
        result[field] = dict(selected=s, control=c, ranks=ranks,
                             ratio=s["rms"]/c["rms"] if c["rms"] else None)
    return result


def centre(points):
    require(points, "empty group")
    return [(x+math.fsum(image(p[k]-x) for p in points)/len(points)) % 100.
            for k, x in enumerate(points[0])]


def nearest(centres, anchor, controls, count=5):
    require(len(controls) >= count and anchor not in controls, "incomplete spatial controls")

    def distance(k):
        return math.hypot(*(image(x-y) for x, y in zip(centres[k], centres[anchor], strict=True)))
    return sorted(controls, key=lambda k: (distance(k), k))[:count]


def relative(a, b, periodic):
    diff = [y-x for x, y in zip(a["mean"], b["mean"], strict=True)]
    if periodic:
        diff = list(map(image, diff))
    return dict(vector=diff, norm=math.hypot(*diff))
