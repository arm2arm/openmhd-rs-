"""Join the original cycle-zero Cartesian CT and Voronoi material integrals."""

import argparse
import gzip
import io
import json
import math
from pathlib import Path
from uuid import UUID

from evolution_inputs import sha
from review_c03_initial import BLAST, CASES, NORMALIZATION, expected
from review_evolution import RawLines
from review_initial import LOCAL_LIMIT, maximum, number, require


SCHEMA = "openmhd-c03-matched-initial-review-v1"
COLUMNS = ("i", "x1v", "j", "x2v", "k", "x3v", "dens", "Etot", "press", "mom1",
           "mom2", "mom3", "Bcc1", "Bcc2", "Bcc3", "ct_divergence")


def ct_cells(table, n):
    row_source = io.BytesIO(table)
    header = row_source.readline().split()
    require(header[:6] == [b"#", b"Athena++", b"data", b"at", b"time=0.000000e+00", b"cycle=0"],
            "actual Athena++ cycle-zero table")
    columns = row_source.readline().decode("ascii").split()
    require(columns[0] == "#" and sorted(columns[1:]) == sorted(COLUMNS),
            "complete CT material, field and divergence columns")
    cells = {}
    offset = None
    for row in row_source:
        words = row.split()
        require(len(words) == len(COLUMNS) and row.endswith(b"\n"), "complete CT cell record")
        z = {column: float(word) for column, word in zip(columns[1:], words)}
        require(all(map(math.isfinite, z.values())), "finite CT cell primitives")
        center = tuple(z[f"x{axis}v"] for axis in (1, 2, 3))
        indices = tuple(int(n * coordinate) for coordinate in center)
        basis = tuple(z[key] - index for key, index in zip(("i", "j", "k"), indices))
        if offset is None:
            offset = basis
        require(basis == offset and all(value.is_integer() for value in basis)
                and all(0 <= index < n and coordinate == (index + 0.5) / n
                        for index, coordinate in zip(indices, center))
                and center not in cells, "unique native Cartesian CT cell indices")
        field = [z[key] for key in ("Bcc1", "Bcc2", "Bcc3")]
        gas = [z[key] for key in ("dens", "mom1", "mom2", "mom3")]
        gas.append(z["Etot"] - 0.5 * math.fsum(b * b for b in field))
        cells[center] = (gas, field, z["press"], z["ct_divergence"])
    require(len(cells) == n**3, "complete CT cell inventory")
    return cells


def measure(table, zipped, selected, rust):
    name, n = selected["fixture"], selected["n"]
    case = rust["case"]
    require(name in CASES and n == 8 and (case["name"], case["n"]) == (name, n)
            and rust["returncode"] == 0 and rust["timed_out"] is False,
            "same completed 8-cubed material fixture")
    reference = ct_cells(table, n)
    differences, analytic_errors, magnetic_errors = [], [], []
    scale = 10. if name == BLAST else 1. / math.sqrt(NORMALIZATION)
    with gzip.GzipFile(fileobj=io.BytesIO(zipped)) as body:
        stream = RawLines(body)
        require(stream.line().split() == [b"openmhd-c03-cartesian-initial-v1", name.encode(), b"8",
                str(case["threads"]).encode(), b"512"], "original Rust fixture header")
        require(stream.line().startswith(b"MODEL "), "original Rust initializer model")
        for i in range(n**3):
            row = stream.line().split()
            require(len(row) == 20 and row[:2] == [b"CELL", f"{303:016x}{i:016x}".encode()],
                    "original canonical Voronoi owner")
            x, y, z, volume, *values = map(number, row[2:])
            center = (x, y, z)
            require(volume == (1 / n)**3 and center in reference, "matching Voronoi and CT coordinates")
            gas = [q / volume for q in values[:5]]
            field = values[9:12]
            gas[4] -= 0.5 * math.fsum(b * b for b in field)
            ct_gas, ct_field, ct_pressure, ct_divergence = reference.pop(center)
            ideal_gas, _, ideal_pressure, ideal_field = expected(name, center, 1 / n)
            error = max(maximum(ct_gas, ideal_gas), maximum(ct_field, ideal_field),
                        abs(ct_pressure - ideal_pressure))
            difference = max(maximum(gas, ct_gas), abs(values[13] - ct_pressure))
            require(error <= LOCAL_LIMIT and difference <= 2 * LOCAL_LIMIT
                    and ct_divergence == 0 and min(ct_pressure, ct_gas[0]) > 0,
                    "analytic CT integrals, recovered pressure, exact CT divergence and matched gas")
            analytic_errors.append(error)
            differences.append(difference)
            magnetic_errors.append(math.dist(field, ct_field) * volume / scale)
        require(not reference and stream.line().split() == [b"END", b"512"], "closed compared cell inventory")
        stream.finish(rust)
    return dict(cells=n**3, max_ct_reference_error=max(analytic_errors), max_material_difference=max(differences),
                relative_voronoi_field_difference=math.fsum(magnetic_errors), ct_max_abs_divergence=0.)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    origin = json.loads((args.inputs / "origin.json").read_bytes())
    ids = [origin[key] for key in ("ct_workflow", "voronoi_workflow", "voronoi_review")]
    require(len(set(ids)) == 3 and all(str(UUID(uid)) == uid for uid in ids), "three original workflow IDs")
    names = ("ct.json", "initial.tab", "voronoi-native.json", "voronoi.gz", "voronoi-review.json")
    files = {name: (args.inputs / name).read_bytes() for name in names}
    require(origin["files"] == {name: sha(body) for name, body in files.items()}, "original paired input bytes")
    ct, native, review = (json.loads(files[name]) for name in ("ct.json", "voronoi-native.json", "voronoi-review.json"))
    require(ct["schema"] == "openmhd-c03-athena-initial-v1" and ct["command"]["returncode"] == 0
            and ct["command"]["timed_out"] is False and "time/nlim=0" in ct["command"]["argv"]
            and ct["table"] == {"sha256": sha(files["initial.tab"]), "bytes": len(files["initial.tab"])}
            and review["schema"] == "openmhd-c03-cartesian-initial-review-v1"
            and review["origin"]["workflow"] == origin["voronoi_workflow"] and review["passed"] is True
            and review["physical_evolution"] is False and review["case"] == native["case"]
            and review["origin"]["files"] == {"native.json": sha(files["voronoi-native.json"]),
                                              "native.gz": sha(files["voronoi.gz"])},
            "same cycle-zero CT state and independently reviewed Voronoi initialization")
    measured = measure(files["initial.tab"], files["voronoi.gz"], ct["case"], native)
    with args.output.open("x") as out:
        json.dump(dict(schema=SCHEMA, passed=True, physical_evolution=False, origin=origin,
                       fixture=ct["case"]["fixture"], **measured), out, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    main()
