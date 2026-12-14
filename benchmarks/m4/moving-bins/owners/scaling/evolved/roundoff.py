"""Reproduce the 32³ geometric stop without motion rates or a graph solve."""
from itertools import product
from math import fsum, prod, sin, tau

N = 32
OBSERVED = 1.1387743712450099e-12


def intervals(x):
    # All site coordinates and gaps are binary rationals. Work in a
    # common integer unit to avoid cancellation across the periodic seam.
    scale = max(v.as_integer_ratio()[1] for v in x)
    a = [int(v*scale) for v in x]
    half_gaps = [(v-u) for u, v in zip(a, a[1:]+[a[0]+scale], strict=True)]
    assert sum(half_gaps) == scale and min(half_gaps) > 0
    exact = [u+v for u, v in zip(half_gaps[-1:]+half_gaps[:-1], half_gaps, strict=True)]
    rounded = [u/(2*scale) for u in half_gaps]
    widths = [u+v for u, v in zip(rounded[-1:]+rounded[:-1], rounded, strict=True)]
    return exact, 2*scale, widths


def volumes(axes):
    rows = [intervals(x) for x in axes]
    scale = prod(r[1] for r in rows)
    integers = [x*y*z for z, y, x in product(*(r[0] for r in rows[::-1]))]
    rounded = [x*y*z for z, y, x in product(*(r[2] for r in rows[::-1]))]
    assert sum(integers) == scale
    return integers, scale, rounded


def inspect(first, second):
    a, d, p = first
    b, e, q = second
    size = max(p[0], q[0])
    residual = fsum(v-u for u, v in zip(p, q, strict=True))
    rounded = fsum(v/e-u/d for u, v in zip(a, b, strict=True))
    delta = [(v*d-u*e)/(d*e) for u, v in zip(a, b, strict=True)]
    local = max(abs((v-u)-change)/max(v, u) for u, v, change in zip(p, q, delta, strict=True))
    return abs(residual)/size, abs(rounded)/size, abs(fsum(delta))/size, local


def main():
    sites = [(i+.5)/N for i in range(N)]
    speeds = [[(.06-.01*j)*sin(tau*x) for x in sites] for j in range(3)]
    result = []
    for windows in (4, 8):
        start = [sites]*3
        before = volumes(start)
        for w in range(windows):
            for tick in range(1, 5):
                t = tick/(2048*windows)
                moved = [[x+t*s for x, s in zip(a, v, strict=True)]
                         for a, v in zip(start, speeds, strict=True)]
                after = volumes(moved)
                ratios = inspect(before, after)
                print(windows, w*4+tick, *ratios)
                result.append((windows, w*4+tick, *ratios))
                before = after
            start = moved
    print("first endpoint prediction", result[4][2], "measured", OBSERVED)
    print("maximum", *[max(v[k] for v in result) for k in range(2, 6)])
    print("excess counts", *[sum(v[k] > 1e-12 for v in result) for k in range(2, 6)])


if __name__ == "__main__":
    main()
