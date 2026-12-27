"""Moving-face pressure candidates and Mach-two comparison for the periodic collision."""
from collections import Counter
import math
from typing import NamedTuple


GAMMA = 5/3
INFLOW, SPEED = 9/8, 7/8
SIDES = (("left", -1), ("right", 1))


def require(ok, label):
    if not ok:
        raise ValueError(label)


class Cell(NamedTuple):
    x: float
    end: float
    rho: float
    p: float
    k: float
    q: float


def cells(n, frame):
    """I is the layer's integrated heat. q is the mean over the entire linear element."""
    require(len(frame) == n and all(len(r) == 3 and all(map(math.isfinite, r)) for r in frame),
            "missing or nonfinite face data")
    gas = []
    for i, (x, q, heat) in enumerate(frame):
        end, qr, _ = frame[(i+1) % n]
        end += i == n-1
        h = end-x
        require(h > 0 and heat > 0, "unordered faces or nonpositive heat")
        rho, p = 1/(n*h), (GAMMA-1)*heat/h
        cell = Cell(x, end, rho, p, p/rho**GAMMA, (q+qr)/2)
        require(all(map(math.isfinite, cell)) and min(cell.rho, cell.p, cell.k) > 0,
                "invalid gas state")
        gas.append(cell)
    return gas


def overlaps(a, b):
    return max(a[0], b[0]) <= min(a[1], b[1])*(1+1e-12)


def jump(downstream, upstream):
    """Independent extrema as in shock-profile. Overlap is necessary but insufficient."""
    def ranges(pair):
        return {k: [min(v), max(v)] for k, v in zip(("rho", "p", "k", "q"), zip(*pair))}

    d, u = ranges(downstream), ranges(upstream)
    flanks = dict(downstream=d, upstream=u)
    for k in d:
        lo, hi = d[k]
        a, b = u[k]
        if lo-b <= max(hi-lo, b-a):
            return dict(reason="no_separated_flanks", flanks=flanks)
    (dl, dh), (ul, uh) = d["rho"], u["rho"]
    (pl, ph), (tl, th) = d["p"], u["p"]
    (vl, vh), (wl, wh) = d["q"], u["q"]
    density = [dl/uh, dh/ul]
    predicted = [((GAMMA+1)*p+GAMMA-1)/((GAMMA-1)*p+GAMMA+1)
                 for p in (pl/th, ph/tl)]
    velocity = [(vl-wh)**2, (vh-wl)**2]
    impulse = [(pl-th)*(1/uh-1/dl), (ph-tl)*(1/ul-1/dh)]
    density_ok, velocity_ok = overlaps(density, predicted), overlaps(velocity, impulse)
    reason = "possible" if density_ok and velocity_ok else "incompatible_jump"
    return dict(reason=reason, flanks=flanks, density_ratio=density,
                predicted_density_ratio=predicted, velocity_jump_squared=velocity,
                predicted_velocity_jump_squared=impulse, density_ok=density_ok, velocity_ok=velocity_ok)


def candidate(gas, sign, t):
    """Search the original half in order, even when the strongest drop lacks support."""
    mid = len(gas)//2
    half = gas[mid:] if sign > 0 else gas[mid-1::-1]
    expected = .5+sign*SPEED*t
    drops = [math.log(a.p/b.p) for a, b in zip(half, half[1:])]
    k = drops.index(max(drops))+1
    if drops[k-1] <= 0:
        return dict(reason="no_drop", expected_x=expected, x=None, x_error=None, outward_error=None,
                    face=None, face_from_centre=None, log_pressure_drop=None)
    face = mid+sign*k
    x = gas[face].x
    point = dict(expected_x=expected, x=x, x_error=x-expected, outward_error=sign*(x-expected),
                 face=face, face_from_centre=k, log_pressure_drop=drops[k-1])
    if k < 3 or len(half)-k < 3:
        return dict(point, reason="insufficient_cells")

    def outward(pair):
        return [(s.rho, s.p, s.k, sign*s.q) for s in pair]

    # Exclude cells k−1 and k adjacent to the chosen face.
    return dict(point, **jump(outward(half[k-3:k-1]), outward(half[k+1:k+3])))


def integrated_error(gas):
    """Final unnormalized L1 over the central window, away from the seam rarefaction."""
    left, right = .5-SPEED/8, .5+SPEED/8
    regions = ((5/16, left, (1., 3/5, INFLOW)),
               (left, right, (16/7, 57/20, 0.)),
               (right, 11/16, (1., 3/5, -INFLOW)))
    require(gas[0].x <= 5/16 and gas[-1].end >= 11/16, "incomplete comparison window")
    terms = {k: [] for k in ("rho", "p", "q")}
    for s in gas:
        for lo, hi, values in regions:
            length = min(s.end, hi)-max(s.x, lo)
            if length > 0:
                for k, target in zip(terms, values):
                    terms[k].append(length*abs(getattr(s, k)-target))
    return {k: math.fsum(v) for k, v in terms.items()}


def measure(n, steps, frames):
    """Diagnostics only. Keep the two sides separate, including unsupported candidates."""
    require(type(n) is int and n >= 4 and n % 2 == 0 and type(steps) is int
            and steps >= 32 and steps % 4 == 0, "grid or clock")
    indices = [i*steps//32 for i in range(33)]
    require(set(indices) <= frames.keys() and
            all(type(j) is int and 0 <= j <= steps for j in frames), "incomplete collision clock")
    cells(n, frames[0])
    for i, (x, q, heat) in enumerate(frames[0]):
        v = 0. if i in (0, n//2) else (INFLOW if i < n//2 else -INFLOW)
        require(max(abs(x-i/n), abs(q-v), abs(n*heat-.9)) <= 1e-12, "collision initial data")
    track, both = [], []
    counts = {name: Counter() for name, _ in SIDES}
    for j in indices[1:]:
        gas = cells(n, frames[j])
        t = j/(8*steps)
        row = dict(step=j, t=t)
        for name, sign in SIDES:
            row[name] = candidate(gas, sign, t)
            counts[name][row[name]["reason"]] += 1
        if all(row[name]["reason"] == "possible" for name, _ in SIDES):
            both.append(j)
        track.append(row)
    final, speed = {}, {}
    for name, sign in SIDES:
        final[name] = track[-1][name]
        # The endpoints are 3/32 and 1/8, independently of flank compatibility.
        first, last = track[23][name]["x"], final[name]["x"]
        if first is None or last is None:
            speed[name] = dict(signed=None, outward=None, error=None)
        else:
            signed = (last-first)/(track[-1]["t"]-track[23]["t"])
            speed[name] = dict(signed=signed, outward=sign*signed, error=sign*signed-SPEED)
    return dict(track=track, counts={k: dict(v) for k, v in counts.items()}, simultaneous_steps=both,
                final=final, speed=speed, l1=integrated_error(gas))
