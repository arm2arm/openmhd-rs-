"""Separate endpoint selection, cadence and spatial sampling in the dust archive."""

import ast
import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import struct
import sys
import zipfile


MANIFEST = "benchmarks/discs/riols-comparison/inputs.sha256"
MAPS = "paper/final/data/dust-sides.npz"
PINS = {
    MANIFEST: "975a6736dfd954eafe9d5d6b486545be883bcb7d7c9bc267f44d92e2eed5a5cf",
    MAPS: "8f68f7416c0c04fa1cf7eb53021e0330440b649f798a81ff91bf6e4f052bdffe",
    "paper/final/figures/make_layers.py": "f386ac6459a791a3470e5d0b51805bdc10c2bc9d54b9bcc7eace0cfd94096113",
    "crates/galaxy-sim/examples/disc.rs": "e9e7d82cfa2ece75bb7a64e17dc40e1fb666d490a81c98e3740bed3baaa7ccf7",
    "benchmarks/discs/dust-layers/layers.py": "b54ec91d8d20eec3263bad818a699659e3f0ca6dcde657a18bdab19d29d079f5",
}
STOKES = {"e": 0.01, "f": 0.03, "d": 0.1, "g": 1.0, "w": 0.1}
WINDOWS = (("e", 100), ("f", 100), ("d", 100), ("g", 100), ("d", 50), ("w", 50))
METRICS = ("gas", "dust", "ratio")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def checked(path, digest):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest, f"changed input {path.name}")
    return data


def table(data):
    return csv.DictReader(io.StringIO(data.decode("ascii")), delimiter="\t")


def history(records, end):
    rows = []
    for record in records:
        row = {k: float(v) for k, v in record.items() if k != "seconds"}
        require(all(map(math.isfinite, row.values()))
                and min(row[k] for k in ("mass", "pressure", "dust", "height", "dust_height")) > 0,
                "invalid physical history")
        if rows and row["time"] == rows[-1]["time"]:
            require(rows.pop() == row, "conflicting physical records at restart")
        require(row["time"] == len(rows) / 10, "missing or unordered history sample")
        rows.append(row)
    require(len(rows) == end * 10 + 1, "incomplete history")
    return rows


def layers(records):
    found = {}
    for record in records:
        name = record["run"]
        r = {k: float(v) for k, v in record.items() if k != "run"}
        key = name, r["start"]
        require(key in WINDOWS and key not in found
                and all(math.isfinite(x) and x > 0 for x in r.values())
                and r["end"] == 2*r["start"] and r["pictures"] == r["start"]/2 + 1
                and r["stokes"] == STOKES[name]
                and math.isclose(r["dust_height"]/r["gas_height"], r["ratio"], rel_tol=2e-5),
                f"invalid layer measurement {key}")
        found[key] = r
    require(set(found) == set(WINDOWS), "incomplete layer inventory")
    return found


def moments(rows):
    """Combine extensive moments before forming each height or ratio."""
    def rms(column, height):
        return math.sqrt(math.fsum(r[column] * r[height]**2 for r in rows)
                         / math.fsum(r[column] for r in rows))

    require(rows, "empty moment window")
    gas = rms("mass", "height")
    dust = rms("dust", "dust_height")
    ratios = [r["dust_height"] / r["height"] for r in rows]
    mean = math.fsum(ratios) / len(rows)
    scatter = math.sqrt(math.fsum((v - mean)**2 for v in ratios) / len(rows))
    return dict(times=[rows[0]["time"], rows[-1]["time"]], count=len(rows),
                gas=gas, dust=dust, ratio=dust/gas,
                instantaneous_ratio=dict(mean=mean, population_std=scatter,
                                         minimum=min(ratios), maximum=max(ratios)))


def contrast(a, b):
    return {key: a[key] - b[key] for key in METRICS}


def window(rows, layer):
    start, end = int(layer["start"]), int(layer["end"])
    dense = rows[10*start:10*end+1]
    require(len(dense) == (end-start)*10 + 1 and
            all(r["time"] == (10*start + i)/10 for i, r in enumerate(dense)),
            "incomplete paired window")
    pictures = dense[::20]
    require(len(pictures) == layer["pictures"] and pictures[-1] is dense[-1], "picture timing")
    middle = len(dense)//2
    first, second = moments(dense[:middle+1]), moments(dense[middle:])
    endpoint = moments(dense[-1:])
    all_rows = moments(dense)
    sampled = moments(pictures)
    binned = dict(gas=layer["gas_height"], dust=layer["dust_height"], ratio=layer["ratio"])
    return dict(window=[start, end], initial_St=layer["stokes"], estimated_St=layer["stopping"],
                layer_cells=layer["dust_height"]/layer["cell"],
                unresolved_upper_limit=layer["dust_height"] < 1.5*layer["cell"],
                endpoint=endpoint, dense=all_rows, pictures=sampled, layer=binned,
                first_half=first, second_half=second,
                second_minus_first=contrast(second, first),
                endpoint_minus_dense=contrast(endpoint, all_rows),
                dense_minus_pictures=contrast(all_rows, sampled),
                pictures_minus_layer=contrast(sampled, binned),
                endpoint_minus_layer=contrast(endpoint, binned))


def map_density(data):
    """Read only the pinned little-endian 60×200 arrays in NPY 1.0 format."""
    require(len(data) >= 10 and data[:8] == b"\x93NUMPY\x01\x00", "unexpected map format")
    offset = 10 + struct.unpack_from("<H", data, 8)[0]
    require(len(data) == offset + 60*200*8, "wrong map payload length")
    header = ast.literal_eval(data[10:offset].decode("ascii").strip())
    require(header == {"descr": "<f8", "fortran_order": False, "shape": (60, 200)},
            "unexpected map layout")
    profile = []
    for values in struct.iter_unpack("<200d", data[offset:]):
        require(all(math.isfinite(x) and x >= 0 for x in values), "invalid map pixel")
        profile.append(math.fsum(values)/200)
    return profile


def endpoint_map(density, final):
    require(len(density) == 60 and final["time"] == 200 and
            all(math.isfinite(v) and v >= 0 for v in density), "wrong map epoch or profile")
    dz = 0.1
    column = dz*math.fsum(density)
    discrepancy = column/final["dust"] - 1
    require(abs(discrepancy) <= 1e-6, "map and simultaneous dust columns differ")
    rms = math.sqrt(math.fsum(v*((i - 29.5)*dz)**2 for i, v in enumerate(density))
                    / math.fsum(density))
    center = (density[29] + density[30])/2
    threshold = center * math.exp(-0.5)

    def first(side):
        left, previous = 0., center
        for i, current in enumerate(side):
            right = (i + 0.5)*dz
            if previous > threshold >= current and center > 0:
                return left + (right-left)*(previous-threshold)/(previous-current)
            left, previous = right, current
        return None

    minus, plus = first(density[29::-1]), first(density[30:])
    hd = None if minus is None or plus is None else (minus + plus)/2
    centroid = final["dust_height"]
    return dict(time=200, column=column, history_column=final["dust"],
                relative_column_error=discrepancy, map_rms=rms, centroid_rms=centroid,
                map_rms_minus_centroid=rms-centroid, minus=minus, plus=plus, Hd=hd,
                Hd_over_centroid_rms=None if hd is None else hd/centroid,
                Hd_over_map_rms=None if hd is None else hd/rms)


def review():
    root = Path(__file__).resolve().parents[4]
    pinned = {key: checked(root/key, digest) for key, digest in PINS.items()}
    files, hashes = {}, {}
    for line in pinned[MANIFEST].decode("ascii").splitlines():
        digest, name = line.split()
        require(name not in files, "duplicate inventory entry")
        files[name] = checked(root/"benchmarks/discs"/name, digest)
        hashes[name] = digest

    layer = layers(table(files["dust-layers/layers.tsv"]))
    series = {}
    for run in STOKES:
        records = table(gzip.decompress(files[f"dust-layers/rows/{run}.tsv.gz"]))
        series[run] = history(records, 100 if run == "w" else 200)
    cases = {}
    with zipfile.ZipFile(io.BytesIO(pinned[MAPS])) as maps:
        require(sorted(maps.namelist()) == sorted(f"{r}.npy" for r in "efdg"), "map inventory")
        for run, start in WINDOWS:
            rows = series[run]
            case = window(rows, layer[run, start])
            if start == 100:
                case["dust_map"] = endpoint_map(map_density(maps.read(f"{run}.npy")), rows[-1])
            cases[f"{run}-{start}"] = case

    narrow, wide = cases["d-50"], cases["w-50"]
    width = {group: {k: wide[group][k]/narrow[group][k] - 1 for k in METRICS}
             for group in ("endpoint", "dense", "pictures", "layer", "first_half", "second_half")}
    return dict(schema="openmhd-riols-centroid-sampling-v1", source_sha256=PINS,
                parent_input_sha256=hashes, cases=cases, W_relative_to_D_50_100=width,
                historical_failures=["D/W gas height", "D/W dust height", "W energy"],
                simultaneous_crossing_over_fitted_gas_height=None, dust_velocity_covariance=None)


if __name__ == "__main__":
    try:
        print(json.dumps(review(), allow_nan=False, indent=2))
    except (OSError, EOFError, ValueError, KeyError, SyntaxError, zipfile.BadZipFile) as exc:
        print(f"Invalid sampling archive: {exc}", file=sys.stderr)
        sys.exit(2)
