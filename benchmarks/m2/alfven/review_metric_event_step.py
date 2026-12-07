"""Independently reconstruct the first coupled Cartesian wave step from its trace."""
import argparse
from collections import Counter
from fractions import Fraction
import gzip
import io
import json
import math
from pathlib import Path

from evolution_inputs import catalog_rows, sha
from jitter_geometry import PeriodicCover
from oblique_wave import AMPLITUDE, END, GUIDE
from review_evolution import RawLines, initial_scales, positions, snapshot, snapshot_header
from review_initial import BUDGET_LIMIT, LOCAL_LIMIT, MEAN_LIMIT, maximum, number, require

VOLUME_LIMIT = 1e-12
AREA_LIMIT = 1e-10
SOLVE_LIMIT = 1e-11
EXCHANGE_ROUNDOFF = 64 * 2.0**-52


def area(encoded_vertices):
    # The independent clipper supplies exact rational vertices in one chart.
    # Round their oriented area components only after summing the fan.
    vertices = [tuple(map(Fraction, v.split(","))) for v in encoded_vertices.decode("ascii").split(";")]
    origin = vertices[0]
    vectors = [tuple(x - a for x, a in zip(p, origin)) for p in vertices[1:]]
    components = (
        sum(u[j] * v[k] - u[k] * v[j] for u, v in zip(vectors, vectors[1:]))
        for j, k in ((1, 2), (2, 0), (0, 1))
    )
    return math.hypot(*(float(c) for c in components)) / 2


def cell_fields(raw):
    cells = {}
    for row in map(bytes.split, raw.splitlines()):
        if row[0] == b"CELL":
            owner = row[1].decode("ascii")
            require(len(row) == 40 and owner not in cells, "unique exported cell")
            values = list(map(number, row[5:]))
            cells[owner] = (values[6], values[7:12], values[16:19])
    return cells


def exchange_error(values, dt):
    old_rate, new_rate = values[6:14], values[14:22]
    predictor_gcl, corrector_gcl = values[22:30], values[30:38]
    predictor, corrector = values[38:46], values[46:54]
    require(len(values) == 54, "eight conserved components per face")
    error = 0.0
    for old, new, pg, cg, p, c in zip(old_rate, new_rate, predictor_gcl, corrector_gcl, predictor, corrector):
        before, after = dt * old, dt * new
        scale = max(abs(before), abs(after), abs(pg), abs(cg), 1e-300)
        pe = abs(p - math.fsum((before, pg))) / scale
        ce = abs(c - math.fsum((0.5 * before, 0.5 * after, cg))) / scale
        error = max(error, pe, ce)
    require(error <= EXCHANGE_ROUNDOFF, "face exchange differs from the Euler or trapezoid rate and GCL term")
    return error


def measure_ledger(rows, before, after, faces, dt, scales):
    a, b = map(cell_fields, (before, after))
    left_faces, right_faces = faces
    require(a.keys() == b.keys(), "same lifted owners on the first step")
    available = left_faces.keys() | right_faces.keys()
    seen = set()
    volume = {k: ([], []) for k in a}
    predictor = {k: [] for k in a}
    corrector = {k: [[] for _ in range(8)] for k in a}
    face_error = area_error = 0.0
    for row in rows:
        require(len(row) == 60 and row[0] == b"EVENT_EXCHANGE", "native shared-face exchange row")
        lo, hi = (s.decode("ascii") for s in row[1:3])
        key = (lo, hi, tuple(map(int, row[3:6])))
        require(key in available and key not in seen, "exact union of canonical stage faces")
        seen.add(key)
        v = list(map(number, row[6:]))
        for reported, faces, rate in ((v[0], left_faces, v[6:14]), (v[1], right_faces, v[14:22])):
            if key in faces:
                require(reported > 0, "positive face suppressed in a physical stage")
                area_error = max(area_error, abs(reported - faces[key]) / faces[key])
            else:
                require(reported == 0 and not any(rate), "absent face has a physical stage rate")
        face_error = max(face_error, exchange_error(v, dt))
        if lo != hi:
            for owner, sign in ((lo, 1), (hi, -1)):
                volume[owner][0].append(sign * math.fsum(v[2:4]))
                volume[owner][1].append(sign * math.fsum(v[4:6]))
                predictor[owner].append(-sign * v[38])
                for bucket, face in zip(corrector[owner], v[46:54]):
                    bucket.append(-sign * face)
    require(seen == available and area_error <= AREA_LIMIT, "complete face union and independent relative area bound")

    volume_error = [0.0, 0.0]
    gas_error = target_error = 0.0
    density_predictor = math.inf
    target_sums = [[], [], []]
    for owner in a:
        v0, q0, b0 = a[owner]
        v1, q1, b1 = b[owner]
        for i, swept in enumerate(volume[owner]):
            error = abs(math.fsum(swept) - (v1 - v0)) / max(v0, v1)
            volume_error[i] = max(volume_error[i], error)
        density_predictor = min(density_predictor, math.fsum((q0[0], *predictor[owner])) / v1)
        conserved = [math.fsum(part) for part in corrector[owner]]
        gas_error = max(gas_error, max(abs(q - (p + d)) / (v1 * s)
                                       for q, p, d, s in zip(q1, q0, conserved, scales)))
        target = [(x * v0 + delta) / v1 for x, delta in zip(b0, conserved[5:])]
        target_error = max(target_error, math.dist(target, b1))
        for bucket, component in zip(target_sums, target):
            bucket.append(v1 * component)
    require(max(volume_error) <= VOLUME_LIMIT and gas_error <= BUDGET_LIMIT,
            "independent corrected volume or gas ledger differs from endpoint")
    volume_total = math.fsum(v[0] for v in b.values())
    target_mean = [math.fsum(col) / volume_total for col in target_sums]
    return dict(preexisting=len(left_faces), endpoint=len(right_faces), union=len(seen),
                born=len(right_faces.keys() - left_faces.keys()), relative_area_error=area_error, exchange_error=face_error,
                relative_volume_error=volume_error, normalized_cell_gas_error=gas_error,
                predictor_min_density=density_predictor, target_mean=target_mean, max_target_field_difference=target_error)


def clock_and_stages(rows, case):
    report = rows[0]
    require(len(report) == 16 and report[0] == b"EVENT_STEP", "certified first Heun interval")
    components, clouds, intervals, bits, maximum_tick, first, last = map(int, report[1:8])
    cap, cfl, old, end, dt, endpoint_weight = map(number, report[10:])
    level = case["event_level"]
    require(10 <= bits <= 20 and maximum_tick == 1 << bits and first == 0
            and 0 < last <= maximum_tick >> level and intervals >= 1 << level and clouds > 0
            and components > 0 and report[8:10] == [b"outgoing", b"smooth"]
            and cap == END / case["cap_count"] and cfl > 0 and old == 0 and 0 < dt == end
            and end == float(Fraction(min(cap, cfl)) * Fraction(last, maximum_tick))
            and endpoint_weight == 0.5 * dt, "actual certified time, cap or Cartesian side")
    if cfl >= cap:
        require((components, clouds, intervals) == (3036, 1, 1 << level), "same registered regular shear clock")
    return dt, event_stage_pair(rows[1:3]), dict(components=components, clouds=clouds, intervals=intervals,
                                               bits=bits, first=first, last=last)


def event_stage_pair(rows):
    require(len(rows) == 2, "both physical stages")
    stages = {}
    for row, name in zip(rows, (b"predictor", b"corrector")):
        require(len(row) == 12 and row[:2] == [b"EVENT_STAGE", name], "ordered physical stages")
        faces, iterations, auxiliary = map(int, row[2:5])
        solve, gcl, rho, pressure, *mean = map(number, row[5:])
        require(faces > 0 and iterations >= 0 and auxiliary > 0 and 0 <= solve <= SOLVE_LIMIT
                and 0 <= gcl <= VOLUME_LIMIT and min(rho, pressure) > 0
                and math.dist(GUIDE, mean) / math.hypot(1, AMPLITUDE) <= MEAN_LIMIT,
                "stage solve, geometry, positivity or magnetic mean gate")
        stages[name.decode("ascii")] = dict(faces=faces, solve=solve, gcl=gcl, min_density=rho, min_pressure=pressure, mean=mean)
    return stages


def measure(raw, catalog, case, native, workers):
    header = raw.split(b"\n", 1)[0] + b"\n"
    expected = [b"m2c-oblique-metric-event-step-v1", case["wave"].capitalize().encode(), b"512", b"4", b"128", b"8"]
    require(header.split() == expected and case["n"] == 8 and case["threads"] == 4
            and case["mesh"] == "regular" and case["motion"] == "deforming"
            and case["cap_count"] == 128 and case["event_level"] == 8
            and case["args"] == ["metric-event-step", case["wave"], "catalog.txt", "4", "128", "8"]
            and native["case"] == case and native["returncode"] == 0 and native["timed_out"] is False
            and sha(catalog) == case["catalog_sha256"] and sha(raw) == native["stdout_sha256"]
            and len(raw) == native["native_stdout_bytes"] and raw.endswith(b"\n")
            and dict(Counter(line.split(b" ", 1)[0].decode("ascii") for line in raw.splitlines())) == native["counts"],
            "exact first-step selection and measured trace")
    initial_end = raw.index(b"\nEND_SNAPSHOT 0\n") + len(b"\nEND_SNAPSHOT 0\n")
    final_start = raw.index(b"\nSNAPSHOT 1 ", initial_end) + 1
    initial, final = raw[len(header):initial_end], raw[final_start:]
    records = [row.split() for row in raw[initial_end:final_start].splitlines()]
    require(len(records) > 3, "complete event phase records")
    dt, stages, clock = clock_and_stages(records, case)
    origin, velocity = {}, {}
    for row, point, speed in catalog_rows(catalog, case["n"]):
        owner = row.split()[1].decode("ascii")
        origin[owner] = tuple(map(Fraction, point))
        velocity[owner] = tuple(Fraction(float(x)) for x in speed.split())
    owners, times, points, windings, baselines = len(origin), (0., dt), [], [], []
    for i, (body, time) in enumerate(zip((initial, final), times)):
        stream = RawLines(io.BytesIO(body))
        snapshot_header(stream.line(), i, owners, time)
        p, w, gas = positions(stream, origin, velocity, i, Fraction(time))
        require(not stream.line(), "exact snapshot end")
        points.append(p)
        windings.append(w)
        baselines.append(gas)
    scales = initial_scales(baselines[0])
    parallel = {"standing": 1, "travelling": 0}[case["wave"]]
    summaries, face_areas = [], []
    for i, (body, time) in enumerate(zip((initial, final), times)):
        stream = RawLines(io.BytesIO(body))
        cover = PeriodicCover(case["n"], points[i], original=origin, winding=windings[i])
        areas = {}

        def observe_face(key, vertices):
            weight = area(vertices)
            require(key not in areas and weight > 0 and math.isfinite(weight), "positive exact reference face area")
            areas[key] = weight

        result = snapshot(stream, cover, workers, i, time, parallel, baselines[0], scales, observe_face=observe_face)
        require(not stream.line() and result["gas_budget"] <= BUDGET_LIMIT
                and result["scaled_mean_drift"] <= MEAN_LIMIT
                and min(result["minimum_pressure"], result["minimum_density"]) > 0, "independent endpoint physical gates")
        require(len(areas) == result["faces"], "exact area coverage of each endpoint")
        summaries.append(result)
        face_areas.append(areas)
    physical = measure_ledger(records[3:], initial, final, face_areas, dt, scales)
    require(physical["born"] > 0 and all(s["faces"] == physical["union"] for s in stages.values())
            and abs(physical["predictor_min_density"] - stages["predictor"]["min_density"]) <= LOCAL_LIMIT
            and math.dist(physical["target_mean"], GUIDE) / math.hypot(1, AMPLITUDE) <= MEAN_LIMIT,
            "born faces, reconstructed predictor density or conservative target mean")
    accepted = summaries[1]
    require(maximum(accepted["volume_mean_B"], stages["corrector"]["mean"]) <= LOCAL_LIMIT
            and abs(accepted["minimum_density"] - stages["corrector"]["min_density"]) <= LOCAL_LIMIT
            and abs(accepted["minimum_pressure"] - stages["corrector"]["min_pressure"]) <= LOCAL_LIMIT,
            "accepted stage summaries differ from its independent endpoint")
    return dict(clock=clock, stages=stages, ledger=physical, initial=summaries[0], final=accepted)


def control():
    sliver = b"1,0,1;1152921504606846977/1152921504606846976,0,1;1,1,1"
    require(float(1 + Fraction(1, 1 << 60)) == 1.0 and area(sliver) == 2.0**-61,
            "independent exact face area survives rounded vertex coincidence")
    # Components have distinct signed rates. The second sample sees a birth.
    old, new = [0.] * 8, [float(i - 3) for i in range(8)]
    p, c = [0.] * 8, [0.03125] * 8
    expected = [r / 32 + 0.03125 for r in new]
    row = [0., 0.5, 0., 0., 0., 0.] + old + new + p + c + p + expected
    require(exchange_error(row, 1 / 16) == 0, "manufactured birth and corrector exchange")
    for i in (38, 48):
        tampered = row.copy()
        tampered[i] += 1 / 128
        try:
            exchange_error(tampered, 1 / 16)
        except ValueError as exc:
            require("Euler or trapezoid" in str(exc), "wrong rejection reason")
        else:
            raise ValueError("modified stage exchange escaped the control")
    return {"passed": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--control", action="store_true")
    args = parser.parse_args()
    if args.control:
        summary = control()
    else:
        read = lambda name: (args.packet / name).read_bytes()
        native, origin = json.loads(read("native.json")), json.loads(read("origin.json"))
        catalog, compressed = read("catalog.txt"), read("native.gz")
        require(origin["files"] == {name: sha(read(name)) for name in ("native.json", "catalog.txt", "native.gz")},
                "original physical and catalog hashes")
        case = native["case"]
        require(case["source"] == origin["source"] and case["build"] == origin["build"], "native source and build")
        result = measure(gzip.decompress(compressed), catalog, case, native, 2)
        summary = dict(schema="m2c-oblique-metric-event-step-review-v2", origin=origin, case=case, passed=True,
                       whole_C02=False, **result)
    with args.output.open("x") as out:
        json.dump(summary, out, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    main()
