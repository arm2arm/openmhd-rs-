"""Measure archived endpoint dust crossings and separate time-mean gas fits."""

import hashlib
import io
import json
import math
from pathlib import Path
import sys
from zipfile import BadZipFile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
CASES = ("e", "f", "d", "g")
SIDE, HEIGHT = 20, 6
MAP = "paper/final/data/dust-sides.npz"
GAS = "benchmarks/discs/dust-layers/gas.tsv"
MANIFEST = "benchmarks/discs/riols-comparison/inputs.sha256"
PINS = {
    MAP: "8f68f7416c0c04fa1cf7eb53021e0330440b649f798a81ff91bf6e4f052bdffe",
    "paper/final/figures/make_layers.py": "f386ac6459a791a3470e5d0b51805bdc10c2bc9d54b9bcc7eace0cfd94096113",
    "crates/galaxy-sim/examples/disc.rs": "e9e7d82cfa2ece75bb7a64e17dc40e1fb666d490a81c98e3740bed3baaa7ccf7",
    "benchmarks/discs/dust-layers/layers.py": "b54ec91d8d20eec3263bad818a699659e3f0ca6dcde657a18bdab19d29d079f5",
    GAS: "b364651d6dd691d71f00f4ca48313842a1574116874edf549664c830d3fe2fab",
    "benchmarks/discs/dust-flux/reduce_flux.py": "3cc9a53a88e33f77fb969cda83d390349bf228ff91f3bdba09e6b4f02553b5bd",
    "benchmarks/discs/riols-comparison/compare.py": "0cdefcfbcd8d15faba96fed888e9c2378a033ba361698ca9195a61447d82537a",
    MANIFEST: "975a6736dfd954eafe9d5d6b486545be883bcb7d7c9bc267f44d92e2eed5a5cf",
}


def require(condition, label):
    if not condition:
        raise ValueError(label)


def verify(body, expected, label):
    require(hashlib.sha256(body).hexdigest() == expected, f"changed input {label}")


def check_relative(value, target, tolerance, label):
    require(math.isfinite(target) and target > 0, f"invalid target for {label}")
    difference = value / target - 1
    require(abs(difference) <= tolerance, f"{label} relative difference {difference}")
    return difference


def density(values):
    require(len(values) >= 2 and len(values) % 2 == 0
            and all(math.isfinite(v) and v >= 0 for v in values)
            and max(values) > 0, "expected a nonempty even profile of nonnegative densities")


def horizontal(grid):
    require(len(grid) == 60 and all(len(row) == 200 for row in grid), "wrong map dimensions")
    require(all(math.isfinite(v) and v >= 0 for row in grid for v in row), "invalid dust map")
    return [math.fsum(row) / 200 for row in grid]


def coarsen(values):
    density(values)
    return [(lo + hi) / 2 for lo, hi in zip(values[::2], values[1::2])]


def moments(values):
    density(values)
    dz = HEIGHT / len(values)
    z = [(i + 0.5 - len(values)/2) * dz for i in range(len(values))]
    mass = math.fsum(values)
    rms = math.sqrt(math.fsum(v*x*x for v, x in zip(values, z)) / mass)
    return dict(bins=len(values), dz=dz, column=mass*dz, rms=rms), z


def crossing(center, outward, dz):
    """Distances and brackets are positive on either side of the midplane."""
    first, bracket, count = None, None, 0
    if center > 0:
        target = math.exp(-0.5) * center
        last, x = center, 0.0
        for i, current in enumerate(outward):
            y = (i + 0.5) * dz
            if last > target >= current:
                count += 1
                if first is None:
                    first = x + (y - x)*(last - target)/(last - current)
                    bracket = [x, y]
            last, x = current, y
    return dict(distance=first, bracket=bracket, count=count)


def difference(a, b):
    return None if a is None or b is None else a - b


def dust(values):
    result, z = moments(values)
    middle = len(values)//2
    center = (values[middle-1] + values[middle]) / 2
    minus = crossing(center, values[:middle][::-1], result["dz"])
    plus = crossing(center, values[middle:], result["dz"])
    a, b = minus["distance"], plus["distance"]
    hd = None if a is None or b is None else (a + b)/2
    peak = max(values)
    return dict(result, center=center, threshold=center*math.exp(-0.5),
                peak_distances=sorted({abs(h) for v, h in zip(values, z) if v == peak}),
                minus=minus, plus=plus, plus_minus=difference(b, a), Hd=hd,
                Hd_over_rms=None if hd is None else hd/result["rms"])


def gas(values):
    result, z = moments(values)
    sample = [(x*x, v) for x, v in zip(z, values) if abs(x) <= 1]
    result.update(fit_samples=len(sample), Hg=None, Hg_over_rms=None,
                  log_intercept=None, log_slope=None, log_residual_rms=None)
    if not sample or min(v for _, v in sample) <= 0:
        return result
    xs = [x for x, _ in sample]
    ys = [math.log(v) for _, v in sample]
    n = len(xs)
    xbar, ybar = math.fsum(xs)/n, math.fsum(ys)/n
    variance = math.fsum((x-xbar)**2 for x in xs)
    if not variance:
        return result
    b = math.fsum((x-xbar)*(y-ybar) for x, y in zip(xs, ys))/variance if min(ys) != max(ys) else 0.
    a = ybar - b*xbar
    residual = math.sqrt(math.fsum((y-a-b*x)**2 for x, y in zip(xs, ys))/n)
    result.update(log_intercept=a, log_slope=b, log_residual_rms=residual)
    if b < 0:
        result["Hg"] = 1/math.sqrt(-2*b)
        result["Hg_over_rms"] = result["Hg"]/result["rms"]
    return result


def two_scales(values, measure, height):
    native, coarse = measure(values), measure(coarsen(values))
    check_relative(coarse["column"], native["column"], 1e-14, "coarsening")
    return dict(density=values, native=native, coarse=coarse,
                height_coarse_minus_native=difference(coarse[height], native[height]))


def summarize(grid, masses, rows, layer):
    require(len(masses) == 60 and len(rows) == 2001 and rows[-1]["time"] == 200
            and (int(layer["start"]), int(layer["end"]), int(layer["pictures"])) == (100, 200, 51),
            "wrong profile support or window")
    final = rows[-1]
    projected = two_scales(horizontal(grid), dust, "Hd")
    endpoint = projected["native"]
    projected.update(time=200, history_column=final["dust"],
                     column_relative_error=check_relative(endpoint["column"], final["dust"], 1e-6, "dust"),
                     history_centroid_rms=final["dust_height"],
                     rms_minus_centroid=endpoint["rms"]-final["dust_height"])

    mean = two_scales([v/(SIDE**2 * 0.1) for v in masses], gas, "Hg")
    column = math.fsum(row["mass"] for row in rows[1000::20])/51
    rms = float(layer["gas_height"])
    mean.update(window=[100, 200], pictures=51, history_column=column,
                column_relative_error=check_relative(mean["native"]["column"], column, 1e-5, "gas"),
                table_rms=rms, rms_relative_error=check_relative(mean["native"]["rms"], rms, 2e-5, "gas RMS"))
    cell, hd = float(layer["cell"]), float(layer["dust_height"])
    return dict(dust_endpoint=projected, gas_time_mean=mean, simultaneous_Hd_over_Hg=None,
                original_rms_window=dict(window=[100, 200], Hd=hd, Hg=rms, ratio=float(layer["ratio"]),
                                         cell=cell, resolved=hd >= 1.5*cell, stokes_input=float(layer["stokes"])))


def review():
    import numpy as np

    files = {path: (ROOT/path).read_bytes() for path in PINS}
    for path, body in files.items():
        verify(body, PINS[path], path)
    # This pinned reader verifies all parent input digests before decompression.
    sys.path.insert(0, str(HERE.parent))
    from compare import archive, history

    tables = archive()
    hashes = {name: digest for digest, name in
              (line.split() for line in files[MANIFEST].decode("ascii").splitlines())}
    layers = [row for row in tables["dust-layers/layers.tsv"] if int(row["start"]) == 100]
    require(sorted(r["run"] for r in layers) == sorted(CASES), "wrong layer inventory")
    profiles = {}
    for line in files[GAS].decode("ascii").splitlines():
        run, *cells = line.split()
        require(run not in profiles, "duplicate gas profile")
        profiles[run] = list(map(float, cells))
    require(set(profiles) == set(CASES), "wrong gas inventory")
    cases = {}
    with np.load(io.BytesIO(files[MAP]), allow_pickle=False) as maps:
        require(sorted(maps.files) == sorted(CASES), "wrong projection inventory")
        for run in CASES:
            grid = maps[run]
            require(grid.shape == (60, 200) and grid.dtype == np.dtype("<f8"), "wrong projection grid")
            table = history(tables[f"dust-layers/rows/{run}.tsv.gz"], 200)
            layer = next(r for r in layers if r["run"] == run)
            cases[run] = summarize(grid.tolist(), profiles[run], table, layer)
    return dict(schema="openmhd-riols-projected-profiles-v1", source_sha256=PINS,
                parent_input_sha256=hashes, cases=cases)


if __name__ == "__main__":
    try:
        print(json.dumps(review(), allow_nan=False, indent=2))
    except (ValueError, KeyError, OSError, EOFError, BadZipFile) as exc:
        print(f"Invalid archive: {exc}", file=sys.stderr)
        sys.exit(2)
