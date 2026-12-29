"""Short-drift material strips on the power histories."""
import json
import math
import sys
from pathlib import Path

import power


def overlap(left, right, center, width):
    """Intersection length in x, on the universal cover of a unit circle."""
    power.require(0 < right-left < 1 and 0 < width < 1, "interval")
    start = left + (center-width/2-left) % 1
    return max(0., min(right, start+width)-start) + max(0., min(right, start+width-1)-left)


def flux(cells, left, right, a):
    pieces = [overlap(left, right, c["x"], c["width"]) for c in cells]
    power.near(math.fsum(pieces)/9, right-left, "strip coverage", 1e-11)
    # Product planes retain dy = dz = 1/3. Average y, integrate z.
    return math.fsum((c["by"]/a**2)*(a**2*h/3)/3 for h, c in zip(pieces, cells))


def rms(values):
    return math.sqrt(math.fsum(v*v for v in values)/len(values))


def strips(cells):
    a = (2-power.WIDTH/2)**-2
    edges = [1/48 + j/12 for j in range(13)]
    x = [u-0.06*math.sin(2*math.pi*u)*power.WIDTH for u in edges]
    errors, null = [], []
    for left, right in zip(x, x[1:]):
        errors.append(flux(cells, left, right, a)*12/power.GUIDE-1)
        null.append((right-left)*12-1)
    power.near(math.fsum(errors)/12, 0., "full section", 1e-10)
    return dict(errors=errors, rms=rms(errors), peak=max(map(abs, errors)),
                null=rms(null), ratio=rms(errors)/rms(null))


def reduce(folder):
    results = power.reduce(folder, "all")
    cases = {}
    for label in results["cases"]:
        law, seed, n, clock = label.split("-")
        if seed in ("gauge", "guide"):
            data = (folder/(label+".txt")).read_text()
            _, cells = power.history(data, law, seed, int(n), int(clock))
            cases[label] = strips(cells)
    improved = {}
    for count in (2, 4):
        coarse, fine = [cases[f"long-guide-{n}-{count}"] for n in (12, 24)]
        improved[count] = fine["rms"] < coarse["rms"] and fine["ratio"] < 1
    return dict(cases=cases, improved=improved)


if __name__ == "__main__":
    print(json.dumps(reduce(Path(sys.argv[1])), indent=2, sort_keys=True, allow_nan=False))
