"""Verify the C03 Cartesian initial integrals from independent analytic box averages."""

import argparse
import gzip
import json
import math
from pathlib import Path
from uuid import UUID

from evolution_inputs import sha
from review_evolution import RawLines
from review_initial import LOCAL_LIMIT, MEAN_LIMIT, maximum, number, require


GAMMA = 5 / 3
EPSILON = 0.2
NORMALIZATION = 4 * math.pi
BLAST = "periodic-blast-v1"
VORTEX = "periodic-orszag-tang-v1"
CASES = (BLAST, VORTEX)
SCHEMA = "openmhd-c03-cartesian-initial-review-v1"


def sinusoid(center, width, harmonic=1):
    frequency = harmonic * math.tau
    low = frequency * (center - width / 2)
    high = frequency * (center + width / 2)
    return (math.cos(low) - math.cos(high)) / (high - low)


def square_sinusoid(center, width):
    low, high = (center - width / 2) * math.tau, (center + width / 2) * math.tau
    return 0.5 - (math.sin(2 * high) - math.sin(2 * low)) / (4 * (high - low))


def expected(name, center, width):
    if name == BLAST:
        hot = math.dist(center, (0.5,) * 3) < 1 / 8
        p = 100. if hot else 1.
        return (1., 0., 0., 0., p / (GAMMA - 1)), (0., 0., 0.), p, (10 / math.sqrt(2), 0., 10 / math.sqrt(2))
    x, y, _ = center
    sinx, siny, sinz = (sinusoid(coordinate, width) for coordinate in center)
    sqx, sqy, sqz = (square_sinusoid(coordinate, width) for coordinate in center)
    rho, p = GAMMA**2 / NORMALIZATION, GAMMA / NORMALIZATION
    v = (-(1 + EPSILON * sinz) * siny, (1 + EPSILON * sinz) * sinx, EPSILON * sinz)
    second_moment = (1 + 2 * EPSILON * sinz + EPSILON**2 * sqz) * (sqx + sqy) + EPSILON**2 * sqz
    gas_energy = p / (GAMMA - 1) + rho * second_moment / 2
    pressure = (GAMMA - 1) * (gas_energy - rho * math.fsum(u * u for u in v) / 2)
    az = (2 * math.cos(math.tau * y) + math.cos(2 * math.tau * x)) / NORMALIZATION**1.5
    magnetic = (-siny / math.sqrt(NORMALIZATION), sinusoid(x, width, 2) / math.sqrt(NORMALIZATION), 0.)
    return (rho, *(rho * u for u in v), gas_energy), (0., 0., az), pressure, magnetic


def initial_model(name):
    if name == BLAST:
        oblique = 10 / math.sqrt(2)
        return GAMMA, 0.02, 10., oblique, 0., oblique
    require(name == VORTEX, "registered C03 initial model")
    return GAMMA, 1., 1 / math.sqrt(NORMALIZATION), 0., 0., 0.


def read_initial(stream, name, n, threads=None):
    header = stream.line().split()
    tag = [b"openmhd-c03-cartesian-initial-v1", name.encode(), str(n).encode()]
    require(len(header) == 5 and header[:3] == tag and header[4] == str(n**3).encode()
            and header[3].isdigit() and not header[3].startswith(b"0")
            and (threads is None or header[3] == str(threads).encode()), "same native fixture and mesh")
    model = stream.line().split()
    gamma, stop, scale, *mean = initial_model(name)
    require(len(model) == 7 and model[0] == b"MODEL" and maximum(list(map(number, model[1:])),
            [gamma, stop, scale, *mean]) <= LOCAL_LIMIT, "initial EOS, target and mean field")
    width = 1 / n
    field, totals = [[] for _ in range(3)], [[] for _ in range(5)]
    magnetic_error, aligned, pressures = [], [], []
    maximum_material_error = 0.
    for i in range(n**3):
        row = stream.line().split()
        require(len(row) == 20 and row[:2] == [b"CELL", f"{303:016x}{i:016x}".encode()],
                "complete canonical cell inventory")
        x, y, z, volume, *values = map(number, row[2:])
        center = tuple((index + 0.5) * width for index in (i % n, (i // n) % n, i // n**2))
        require((x, y, z) == center and volume == width**3, "registered Cartesian integrals")
        q, a, phi, b, rho, p = values[:5], values[5:8], values[8], values[9:12], values[12], values[13]
        material, target_a, target_p, target_b = expected(name, center, width)
        normalized = [value / volume for value in q]
        normalized[4] -= math.fsum(value**2 for value in b) / 2
        error = maximum(normalized, material)
        maximum_material_error = max(maximum_material_error, error)
        require(error <= LOCAL_LIMIT and maximum(a, target_a) <= LOCAL_LIMIT and phi == 0
                and abs(rho - material[0]) <= LOCAL_LIMIT and abs(p - target_p) <= LOCAL_LIMIT
                and min(rho, p) > 0, "material integrals, potential and recovered gas pressure")
        if name == BLAST:
            require(maximum(b, target_b) <= LOCAL_LIMIT, "uniform oblique blast field")
        else:
            require(abs(b[2]) <= LOCAL_LIMIT, "vortex starts with an in-plane magnetic field")
        for data, item in zip(field, b):
            data.append(item * volume)
        for data, item in zip(totals, q):
            data.append(item)
        magnetic_error.append(math.dist(b, target_b) * volume / scale)
        aligned.append(math.fsum(actual * exact for actual, exact in zip(b, target_b)) * volume)
        pressures.append(p)
    measured_mean = list(map(math.fsum, field))
    require(math.dist(mean, measured_mean) <= MEAN_LIMIT * scale and math.fsum(aligned) > 0,
            "reconstructed magnetic mean and orientation")
    require(stream.line().split() == [b"END", str(n**3).encode()], "complete initial field export")
    return dict(cells=n**3, mean_field=measured_mean, conserved_totals=list(map(math.fsum, totals)),
                minimum_pressure=min(pressures), maximum_pressure=max(pressures),
                max_material_error=maximum_material_error, relative_magnetic_l1=math.fsum(magnetic_error))


def measure(stream, native):
    case = native["case"]
    name, n, threads = case["name"], case["n"], case["threads"]
    require(name in CASES and n in (8, 16, 32, 64) and threads > 0
            and case["args"] == [name, str(n), str(threads)]
            and native["returncode"] == 0 and native["timed_out"] is False, "registered completed initial fixture")
    result = read_initial(stream, name, n, threads)
    stream.finish(native)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    origin = json.loads((args.inputs / "origin.json").read_bytes())
    paths = {name: args.inputs / name for name in ("native.json", "native.gz")}
    require(str(UUID(origin["workflow"])) == origin["workflow"]
            and origin["files"] == {name: sha(path.read_bytes()) for name, path in paths.items()},
            "same original initial state packet")
    native = json.loads(paths["native.json"].read_bytes())
    require(all(origin[key] == native["case"][key] for key in ("source", "build", "binary")),
            "same original executable identity")
    with gzip.open(paths["native.gz"], "rb") as copy:
        measured = measure(RawLines(copy), native)
    with args.output.open("x") as out:
        json.dump(dict(schema=SCHEMA, passed=True, case=native["case"], origin=origin,
                       physical_evolution=False, **measured), out, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    main()
