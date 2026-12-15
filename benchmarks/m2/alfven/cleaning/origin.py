"""Reconstruct the auxiliary-grid origin from B01 old and predicted gas states."""
from fractions import Fraction
import math
import struct

from replay import BINARY, SOURCE, identity, require, sha


TICKS = 1 << 20
U = 2.**-53
GAMMA = (512 + 16)*U / (1 - (512 + 16)*U)
DOMAIN = b"m2c-oblique-metric-split-resolved-limiters-window-v1"
BOOSTS = [(0., 0., 0.), (2., -1., .5), (10., 7., -3.)]


def checkpoint(raw, label, window, expected):
    """Read the S9 position from an already pinned original checkpoint."""
    require(sha(raw) == expected and identity(raw) == (SOURCE, BINARY), "sealed original checkpoint")
    return _read_origin(raw, label, window)


def strict_checkpoint(raw, label, window, expected):
    """Read an unmodified checkpoint belonging to the W1–9 strict build."""
    from early import STRICT
    require(type(window) is int and 1 <= window <= 9 and sha(raw) == expected
            and identity(raw) == STRICT, "sealed strict checkpoint")
    return _read_origin(raw, label, window)


def _read_origin(raw, label, window):
    wave, index = label.split("-")
    require(wave in ("standing", "travelling") and index in ("0", "1", "2")
            and struct.unpack_from("<3d", raw, 32) == BOOSTS[int(index)], "registered boost")
    length, name_length = struct.unpack_from("<QQ", raw, 136)
    require(name_length == len(DOMAIN) and length == 8 + len(DOMAIN) + 40 + 24
            and raw[152:152+len(DOMAIN)] == DOMAIN, "resolved-limiters metadata")
    start = 144 + length
    n, level, time = struct.unpack_from("<QQd", raw, start-24)
    require(n == window and level == 8 and math.isfinite(time) and 0 < time < 1
            and struct.unpack_from("<6d", raw, start) == (0., 0., 0., 1., 1., 1.)
            and struct.unpack_from("<d", raw, start+112)[0] == time, "window, time or domain")
    origin = struct.unpack_from("<3d3q", raw, start+120)
    require(all(0 <= v < 1 for v in origin[:3]), "canonical auxiliary origin")
    return time, origin


def means(volumes, states):
    """Return ordered, compensated, absolute and mass-weighted velocity triples."""
    require(len(volumes) == len(states) > 0, "aligned stages")
    total = 0.
    bulk = [0., 0., 0.]
    terms = [[], [], []]
    for v, q in zip(volumes, states):
        require(len(q) >= 4 and v > 0 and math.isfinite(v) and q[0] > 0
                and all(map(math.isfinite, q[:4])), "positive finite stage gas and volume")
        total += v
        rho = q[0]/v
        for k in range(3):
            bulk[k] += v*((q[k+1]/v)/rho)
            terms[k].append(v*(q[k+1]/q[0]))
    volume = math.fsum(volumes)
    mass = math.fsum(q[0] for q in states)
    require(abs(volume-1.) <= 2e-12, "unit box")
    return [[x/total for x in bulk],
            [math.fsum(xs)/volume for xs in terms],
            [math.fsum(map(abs, xs))/volume for xs in terms],
            [math.fsum(q[j] for q in states)/mass for j in (1, 2, 3)]]


def shift(x, turns, d):
    require(math.isfinite(d) and abs(d) < 1 and 0 <= x < 1, "single wrapped interval")
    if d < -x:
        x = 1 + (x+d)
        turns -= 1
    elif d >= 1-x:
        x = d-(1-x)
        turns += 1
    else:
        x += d
    if x == 1.:
        x = 0.
        turns += 1
    require(0 <= x < 1 and -(1 << 63) <= turns < (1 << 63), "origin winding range")
    return x, turns


def check_means(data):
    require(len(data) == 4 and all(len(row) == 3 and all(
            type(x) is float and math.isfinite(x) for x in row) for row in data), "finite velocity means")
    for rounded, signed, absolute in zip(*data[:3]):
        require(abs(signed) <= absolute and abs(rounded-signed) <= 4*GAMMA*absolute,
                "ordered and compensated volume means")


def audit(opening, endpoint, rows, clock, ticks):
    start, original = opening
    end, target = endpoint
    require(clock["ticks"] == TICKS and start == clock["start"] and clock["duration"] > 0
            and end == start + clock["duration"] and len(rows) == len(ticks) > 0, "registered window clock")
    unit = Fraction(clock["duration"])/TICKS
    path = list(original)
    sums = [[[], [], [], []] for _ in range(3)]
    before = 0
    crossings = 0
    for interval, expected in zip(rows, ticks):
        first, last, dt, old, pred = interval
        require(type(first) is type(last) is int and before == first < last <= TICKS
                and [first, last] == expected[:2] and dt == float(unit*(last-first)), "registered step")
        check_means(old)
        check_means(pred)
        for k in range(3):
            ordered, signed, absolute, mass = [0.5*(a[k]+b[k]) for a, b in zip(old, pred)]
            require(max(abs(dt*old[0][k]), abs(dt*signed)) < 1, "single predictor or corrector crossing")
            position, turns = shift(path[k], path[k+3], dt*ordered)
            crossings += abs(turns-path[k+3])
            path[k], path[k+3] = position, turns
            for values, value in zip(sums[k], (dt*signed, 4*GAMMA*dt*absolute + 8*U,
                                               dt*old[1][k], dt*mass)):
                values.append(value)
        before = last
    require(before == TICKS and struct.pack("<3d3q", *path) == struct.pack("<3d3q", *target),
            "exact terminal wrapped origin and signed winding")
    residuals = []
    for k, (heun, limits, euler, mass) in enumerate(sums):
        delta = [original[k], -target[k], original[k+3]-target[k+3]]
        error, initial_only, mass_weighted = [abs(math.fsum(delta+values)) for values in (heun, euler, mass)]
        budget = math.fsum(limits)
        require(error <= budget, "lifted S9 endpoint error")
        residuals.append(dict(error=error, budget=budget, ratio=error/budget,
                              initial_only=initial_only, mass_weighted=mass_weighted))
    return dict(intervals=len(rows), crossings=crossings, axes=residuals,
                distinguishes={test: any(axis[test] > axis["budget"] for axis in residuals)
                               for test in ("initial_only", "mass_weighted")})
