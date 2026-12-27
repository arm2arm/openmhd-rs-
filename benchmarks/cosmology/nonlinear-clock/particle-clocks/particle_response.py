"""Directional response to changing the coarse and individual time settings."""
import math

FIRST = {"pm": ("fine", "coarse"), "local": ("local", "coarse")}
OTHER = {"pm_tight": ("joint", "local"), "local_fine": ("joint", "fine")}


def require(condition, label):
    if not condition:
        raise ValueError(label)


def image(value):
    """Minimum image in the 100 Mpc/h box, retaining tiny subcell differences."""
    if -50 <= value < 50:
        return value
    return value - 100*math.floor((value+50)/100)


def subtract(left, right, periodic):
    require(len(left) == len(right) > 0, "unequal field sizes")
    result, wrapped = [], 0
    for a, b in zip(left, right):
        require(len(a) == len(b) == 3, "three components")
        raw = tuple(x-y for x, y in zip(a, b))
        require(all(map(math.isfinite, raw)), "nonfinite response")
        vector = tuple(map(image, raw)) if periodic else raw
        wrapped += vector != raw
        result.append(vector)
    return result, wrapped


def describe(ids, vectors, wraps):
    lengths = [math.hypot(*row) for row in vectors]
    n = len(ids)
    require(n == len(lengths) and n > 0, "unaligned responses")
    order = sorted(range(n), key=lambda i: (-lengths[i], ids[i]))
    upper = order[:(n+99)//100]
    square = math.fsum(r*r for r in lengths)

    def percentile(p):
        j, rem = divmod((n-1)*p, 100)
        low = lengths[order[-1-j]]
        return low if not rem else low+(lengths[order[-2-j]]-low)*rem/100

    return dict(rms=math.sqrt(square/n), median=percentile(50), p95=percentile(95), p99=percentile(99),
                maximum=lengths[order[0]], maximum_id=ids[order[0]], wrapped=wraps,
                upper_count=len(upper), upper_share=math.fsum(lengths[i]**2 for i in upper)/square
                if square else None), {ids[i] for i in upper}


def analyze(ids, states, periodic):
    require(len(ids) > 0 and all(a < b for a, b in zip(ids, ids[1:])), "sorted unique IDs")
    expanded = "joint" in states
    expected = {"coarse", "fine", "local"} | ({"joint"} if expanded else set())
    require(set(states) == expected and all(len(v) == len(ids) for v in states.values()), "clock matrix")
    pairs = {**FIRST, **(OTHER if expanded else {})}
    vectors, tails, rows = {}, {}, {}
    for key, (a, b) in pairs.items():
        vectors[key], count = subtract(states[a], states[b], periodic)
        rows[key], tails[key] = describe(ids, vectors[key], count)
    if expanded:
        delta, count = subtract(vectors["local_fine"], vectors["local"], periodic)
        other, _ = subtract(vectors["pm_tight"], vectors["pm"], periodic)
        residual, _ = subtract(delta, other, periodic)
        largest = max(abs(x) for field in states.values() for vec in field for x in vec)
        scale = max(100. if periodic else 1., largest)
        require(max(abs(x) for vec in residual for x in vec) <= 32*math.ulp(scale),
                "clock interaction inconsistent")
        rows["interaction"], _ = describe(ids, delta, count)
    norm = len(ids)*rows["pm"]["rms"]*rows["local"]["rms"]
    dot = math.fsum(x*y for a, b in zip(vectors["pm"], vectors["local"]) for x, y in zip(a, b))
    return dict(responses=rows, cosine=dot/norm if norm else None,
                shared_upper_ids=len(tails["pm"] & tails["local"]) if norm else None)
