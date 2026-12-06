"""Compare one native C02 initial snapshot with independently certified cell harmonics."""
import argparse
from collections import defaultdict
from fractions import Fraction
import gzip
import io
import json
import math
from pathlib import Path
import re
import struct

from initial_geometry import require
from oblique_wave import AMPLITUDE, END, GAMMA, GUIDE, point, primitive

LOCAL_LIMIT = 2e-11
MEAN_LIMIT = 1e-9
BUDGET_LIMIT = 1e-10
WORD = re.compile(rb"[0-9a-f]{16}")


def number(word):
    require(WORD.fullmatch(word), "noncanonical floating-point word")
    value = struct.unpack(">d", bytes.fromhex(word.decode("ascii")))[0]
    require(math.isfinite(value), "nonfinite floating-point word")
    return value


def maximum(left, right):
    require(len(left) == len(right) and len(left) > 0, "component count")
    return max(abs(a - b) for a, b in zip(left, right))


def cycle_error(actual, expected):
    require(len(actual) == len(expected) and len(actual) >= 3, "polygon vertex count")
    return min(max(maximum(v, expected[(i + j) % len(expected)]) for i, v in enumerate(actual))
               for j in range(len(expected)))


def opposed_faces(face_ids, nfaces):
    require(set(face_ids) == set(range(nfaces)), "native shared-face coverage")
    for incidents in face_ids.values():
        require(len(incidents) == 2, "two owners per face")
        owner, peer, image, sign = incidents[0]
        require(incidents[1] == (peer, owner, tuple(-v for v in image), -sign), "opposed shared native incidences")


def field_values(values, cell, parallel, *, projected_initial=False):
    x, c, volume = values[:3], values[3:6], values[6]
    q, a, phi = values[7:12], values[12:15], values[15]
    magnetic, rho, pressure = values[16:19], values[19], values[20]
    analytic_q, analytic_b, analytic_a, divergence = values[21:26], values[26:29], values[29:32], values[32:35]
    require(len(values) == 35 and x == cell["position"] and volume > 0 and q[0] > 0 and rho > 0 and pressure > 0, "cell position, size or positivity")
    ref_volume = cell["volume"]
    bounds = list(map(Fraction, cell["harmonic_bounds"]))
    require(len(bounds) == 4 and all(0 <= bounds[i + 1] - bounds[i] <= Fraction(1, 1 << 94) for i in (0, 2)), "reference harmonic precision")
    cosine, sine = (float((bounds[i] + bounds[i + 1]) / 2) for i in (0, 2))
    state = primitive(cosine, sine, parallel)
    expected_q = [ref_volume * z for z in (1., *state["velocity"], state["energy_density"])]
    centroid = [g + d for g, d in zip(x, cell["centroid_offset"])]
    expected_a = point(centroid, 0., parallel)["potential"]
    recovered_p = (GAMMA - 1) * (q[4] / volume - .5 * (sum(v*v for v in q[1:4]) / (q[0] * volume) + sum(b*b for b in magnetic)))
    errors = {
        "volume_relative": abs(volume - ref_volume) / ref_volume,
        "centroid_offset": maximum(c, cell["centroid_offset"]),
        "conserved_per_volume": maximum(q, expected_q) / ref_volume,
        "reported_analytic_conserved_per_volume": maximum(analytic_q, expected_q) / ref_volume,
        "reported_analytic_mean_B": maximum(analytic_b, state["magnetic"]),
        "reported_analytic_potential": maximum(analytic_a, expected_a),
        "density": max(abs(rho - 1.), abs(rho - q[0] / volume)),
        "pressure_from_stored_state": abs(recovered_p - pressure),
        "phi": abs(phi),
    }
    if not projected_initial:
        errors["centroid_potential"] = maximum(a, expected_a)
    for k, value in errors.items():
        require(value <= LOCAL_LIMIT, f"{cell['id']} {k}={value}")
    return errors, q, magnetic, math.dist(magnetic, state["magnetic"]), divergence, rho, pressure


def compare(raw, reference, wave, threads):
    parallel = {"travelling": 0, "standing": 1}[wave]
    cells = reference["cells"]
    require(reference["schema"] == "m2c-initial-wave-geometry-v1" and len(cells) == reference["n"]**3
            and len({cell["id"] for cell in cells}) == len(cells), "independent cell inventory")
    stream = io.BytesIO(raw)
    header = stream.readline().split()
    require(len(header) == 18 and header[:4] == [b"m2c-oblique-alfven-v1", wave.capitalize().encode(), str(threads).encode(), b"0"], "native initial header")
    numbers = list(map(number, header[4:]))
    scale = math.sqrt(1 + AMPLITUDE**2)
    expected = [END, GAMMA, scale, *GUIDE, *(parallel * b for b in GUIDE)]
    require(maximum(numbers[:9], expected) <= LOCAL_LIMIT and all(v > 0. for v in numbers[9:]), "wave convention or conservation scales")
    first = stream.readline().split()
    require(len(first) == 5 and first[:4] == [b"SNAPSHOT", b"0", str(len(cells)).encode(), str(reference["faces"]).encode()]
            and number(first[4]) == 0., "initial snapshot header")

    maxima, face_ids = {}, defaultdict(list)
    totals = [[] for _ in range(5)]
    field = [[] for _ in range(3)]
    divergence2 = [[] for _ in range(3)]
    l1 = []
    pressure_min, rho_min = math.inf, math.inf
    for cell in cells:
        owner = cell["id"]
        tokens = stream.readline().split()
        require(len(tokens) == 40 and tokens[:5] == [b"CELL", owner.encode(), b"0", b"0", b"0"], "native cell identity/order")
        v = list(map(number, tokens[5:]))
        errors, q, magnetic, error_b, div, rho, pressure = field_values(v, cell, parallel)
        pressure_min, rho_min = min(pressure, pressure_min), min(rho, rho_min)
        volume = v[6]
        for k, amount in enumerate(q):
            totals[k].append(amount)
        for k in range(3):
            field[k].append(volume * magnetic[k])
            divergence2[k].append(volume * div[k]**2)
        l1.append(volume * error_b)
        polygons = {(peer, tuple(image)): verts for peer, image, verts in cell["polygons"]}
        require(len(polygons) == len(cell["polygons"]), "reference polygon identities")
        for _ in range(len(polygons)):
            row = stream.readline().split()
            require(len(row) >= 18 and row[:2] == [b"POLYGON", owner.encode()], "native polygon owner")
            index, sign = int(row[2]), int(row[3])
            peer, image = row[4].decode("ascii"), tuple(map(int, row[5:8]))
            count = int(row[8])
            require(0 <= index < reference["faces"] and sign in (-1, 1) and len(row) == 9 + 3*count
                    and (peer, image) in polygons, "native polygon key or size")
            coords = list(map(number, row[9:]))
            vertices = [coords[i:i+3] for i in range(0, len(coords), 3)]
            error = cycle_error(vertices, polygons.pop((peer, image)))
            require(error <= LOCAL_LIMIT, f"{owner} outward polygon vertices differ by {error}")
            errors["oriented_polygon_position"] = max(errors.get("oriented_polygon_position", 0.), error)
            face_ids[index].append((owner, peer, image, sign))
        require(not polygons, "missing native polygon")
        for k, error in errors.items():
            maxima[k] = max(maxima.get(k, 0.), error)
    require(stream.readline().split() == [b"END_SNAPSHOT", b"0"] and stream.read() == b"", "native snapshot termination")
    opposed_faces(face_ids, reference["faces"])
    actual = list(map(math.fsum, totals))
    expected_q = [1., *(parallel * b for b in GUIDE), primitive(0., 0., parallel)["energy_density"]]
    budget = max(abs(q0 - q1) / norm for q0, q1, norm in zip(actual, expected_q, numbers[9:]))
    mean = list(map(math.fsum, field))
    mean_error = math.dist(mean, GUIDE) / scale
    require(budget <= BUDGET_LIMIT and mean_error <= MEAN_LIMIT, f"global budgets {budget}, mean field {mean_error}")
    return dict(schema="m2c-initial-wave-review-v1", wave=wave, n=reference["n"], mesh=reference["mesh"],
                cells=len(cells), faces=len(face_ids), catalog_sha256=reference["catalog_sha256"], maximum=maxima,
                gas_totals=actual, scaled_gas_budget_error=budget, volume_weighted_field=mean, scaled_mean_field_error=mean_error,
                minimum_pressure=pressure_min, minimum_density=rho_min, volume_weighted_B_L1_over_amplitude=math.fsum(l1)/AMPLITUDE,
                divergence_rms=dict(zip(("cell_ls","face_mean","face_limited"), (math.sqrt(math.fsum(x)) for x in divergence2))),
                passed=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stdout_gz", type=Path)
    parser.add_argument("geometry_gz", type=Path)
    parser.add_argument("wave", choices=("travelling","standing"))
    parser.add_argument("threads", type=int)
    parser.add_argument("result", type=Path)
    args = parser.parse_args()
    result = compare(gzip.decompress(args.stdout_gz.read_bytes()), json.loads(gzip.decompress(args.geometry_gz.read_bytes())), args.wave, args.threads)
    with args.result.open("x") as out:
        json.dump(result, out, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")
