"""Read 61-bin dust snapshots. Emit JSON, using null for unsupported quantities."""

import argparse
import csv
import json
import math
from pathlib import Path


HEADER = "step time bin z volume gas_mass dust_mass volume_w dust_w".split()
MID, N, DZ = 30, 61, 6 / 61
Z = [(j - MID) * DZ for j in range(N)]


def read_frame(directory, index):
    path = directory / f"dust-{index:08d}.tsv"
    with path.open(newline="", encoding="ascii") as stream:
        header, *rows = csv.reader(stream, delimiter="\t")
    if header != HEADER or len(rows) != N:
        raise ValueError(f"{path}: expected the dust header and {N} bins")
    sums = []
    for j, row in enumerate(rows):
        step, time, number, z, *raw = row
        time, z = float(time), float(z)
        v, g, d, vw, dw = values = tuple(map(float, raw))
        if (int(step) != index or int(number) != j or abs(time - index / 10) > 1e-12
                or abs(z - Z[j]) > 1e-12 or not all(map(math.isfinite, (time, z, *values)))
                or min(v, g, d) < 0 or (v == 0 and any(values)) or (d == 0 and dw != 0)):
            raise ValueError(f"{path}: invalid bin {j}")
        sums.append(values)
    return sums


def crossing(dust, direction):
    """First outward crossing on one side. Never interpolate across missing support."""
    previous = dust[MID]
    if not previous:
        return None
    target = previous * math.exp(-0.5)
    for i in range(1, MID + 1):
        current = dust[MID + direction * i]
        if current is None:
            return None
        if current <= target:
            return DZ * (i - 1 + (previous - target) / (previous - current))
        previous = current
    return None


def gas_width(gas):
    """Unweighted OLS with a free intercept on the entire central interval."""
    points = [(z * z, rho) for z, rho in zip(Z, gas) if abs(z) <= 1]
    if any(not rho for _, rho in points):
        return None
    x = [xx for xx, _ in points]
    y = [math.log(rho) for _, rho in points]
    if min(y) == max(y):
        return None
    mx, my = math.fsum(x) / len(x), math.fsum(y) / len(y)
    slope = math.fsum((xx - mx) * (yy - my) for xx, yy in zip(x, y)) / math.fsum((xx - mx)**2 for xx in x)
    return 1 / math.sqrt(-2 * slope) if slope < 0 else None


def quotient(a, b):
    return a / b if a is not None and b is not None and b != 0 else None


def diffusion(c, k):
    return quotient(-c, k) if c is not None else None


def heights(gas, dust):
    minus, plus = crossing(dust, -1), crossing(dust, 1)
    hd = (minus + plus) / 2 if minus is not None and plus is not None else None
    hg = gas_width(gas)
    return dict(Hd_minus=minus, Hd_plus=plus, Hd=hd, Hg=hg, Hd_over_Hg=quotient(hd, hg))


def profiles(sums):
    """C is the dust density/velocity covariance. K is the signed denominator."""
    volume, mass, grains, vw, dw = zip(*sums)
    total = math.fsum(volume)
    if not total:
        raise ValueError("snapshot has no represented volume")
    gas = list(map(quotient, mass, volume))
    dust = list(map(quotient, grains, volume))
    ratio = list(map(quotient, grains, mass))
    c = [dw[j] / v - dust[j] * (vw[j] / v) if v else None for j, v in enumerate(volume)]
    k = [None] * N
    for j in range(1, N - 1):
        if gas[j] and ratio[j - 1] is not None and ratio[j + 1] is not None:
            k[j] = gas[j] * (ratio[j + 1] - ratio[j - 1]) / (2 * DZ)
    return dict(gas=gas, dust=dust, C=c, K=k, Dz=list(map(diffusion, c, k)),
                relative_volume=[v / total * N for v in volume])


def mean(values):
    """Equal-cadence trapezoids over the requested interval, with no gap filling."""
    if None in values:
        return None
    if len(values) == 1:
        return values[0]
    return math.fsum((a + b) / 2 for a, b in zip(values, values[1:])) / (len(values) - 1)


def statistics(columns):
    return dict(mean={k: mean(v) for k, v in columns.items()},
                undefined={k: v.count(None) for k, v in columns.items()})


def reduce_window(directory, first, last):
    if not 0 <= first <= last:
        raise ValueError("expected 0 <= FIRST <= LAST")
    steps = range(first, last + 1)
    frames = [profiles(read_frame(directory, i)) for i in steps]
    samples = [heights(f["gas"], f["dust"]) for f in frames]
    height_stats = statistics({k: [h[k] for h in samples] for k in samples[0]})
    bins = []
    for j, z in enumerate(Z):
        cols = {key: [f[key][j] for f in frames] for key in frames[0]}
        stats = statistics(cols)
        c, k = stats["mean"]["C"], stats["mean"]["K"]
        bins.append(dict(bin=j, z=z, **stats,
                         Dz_from_means=diffusion(c, k),
                         zero_gradient=cols["K"].count(0), empty=cols["relative_volume"].count(0),
                         gas_free=cols["gas"].count(0), dust_free=cols["dust"].count(0),
                         min_relative_volume=min(cols["relative_volume"])))
    height_stats["ratio_of_means"] = quotient(height_stats["mean"]["Hd"], height_stats["mean"]["Hg"])
    height_stats["from_mean_profiles"] = heights(*([b["mean"][key] for b in bins] for key in ("gas", "dust")))
    height_stats["frames"] = [dict(step=i, time=i / 10, **h) for i, h in zip(steps, samples)]
    return dict(first=first, last=last, duration=(last - first) / 10, heights=height_stats, bins=bins)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("first", type=int)
    parser.add_argument("last", type=int)
    args = parser.parse_args()
    print(json.dumps(reduce_window(args.directory, args.first, args.last), allow_nan=False, indent=2))
