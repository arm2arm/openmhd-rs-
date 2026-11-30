"""Measure the auxiliary-origin, imposed-field gauge and magnetic mean on a published S20 trajectory."""
import argparse
import gzip
import hashlib
import io
import json
import tarfile
from decimal import Decimal as D, localcontext
from fractions import Fraction
from pathlib import Path

from review_event_initial import inspect as initial_state
from review_event_initial import number, require


LIMITS = {
    "origin": D("1e-10"),
    "gauge_offset": D("1e-10"),
    "mean_field": D("1e-9"),
    "reported_mean": D("2e-12"),
}


def word(value):
    return D.from_float(number(value))


def cross(a, b):
    return tuple(a[(i + 1) % 3] * b[(i + 2) % 3] - a[(i + 2) % 3] * b[(i + 1) % 3] for i in range(3))


def moments(cells):
    """Return volume-weighted velocity and field from integrated mass and momentum."""
    volume = D(0)
    velocity = [D(0)] * 3
    field = [D(0)] * 3
    for size, mass, momentum, magnetic in cells:
        require(size > 0 and mass > 0, "positive cell volume and mass")
        volume += size
        for k in range(3):
            velocity[k] += size * momentum[k] / mass
            field[k] += size * magnetic[k]
    require(volume > 0, "empty stage")
    return tuple(v / volume for v in velocity), tuple(b / volume for b in field)


def origins(previous, old_bulk, predicted_bulk, step):
    predictor = tuple(x + step * u for x, u in zip(previous, old_bulk))
    corrector = tuple(x + step * (u + v) / 2 for x, u, v in zip(previous, old_bulk, predicted_bulk))
    return predictor, corrector


def deviations(row, expected_origin, gauge, measured_mean, imposed_mean, width, anchor, field_scale):
    winding, position, offset, reported_mean = row
    require(all(lo <= p < lo + length for lo, p, length in zip(anchor, position, width)), "wrapped auxiliary origin")
    return {
        "origin": max(abs(p + n * length - x) / length
                      for p, n, length, x in zip(position, winding, width, expected_origin)),
        "gauge_offset": max(abs(k - expected) for k, expected in zip(offset, gauge)) / (max(width) * field_scale),
        "mean_field": max(abs(b - want) for b, want in zip(measured_mean, imposed_mean)) / field_scale,
        "reported_mean": max(abs(b - actual) for b, actual in zip(reported_mean, measured_mean)) / field_scale,
    }


def sha(data):
    return hashlib.sha256(data).hexdigest()


def replay(stream, literal, parent, pins):
    digest = hashlib.sha256()
    nbytes = 0

    def line():
        nonlocal nbytes
        data = stream.readline()
        digest.update(data)
        nbytes += len(data)
        return data

    sites = {s["id"] for s in literal["sites"]}
    initial = b"".join(line() for _ in range(len(sites) + 3))
    require(sha(initial) == pins["original_initial_stdout"], "initial trajectory identity")
    initial_state(literal, initial)
    header, scales, *rows = initial.decode("ascii").splitlines()
    require(header == "m2c-s20-initial-v1 69", "original S20 family")
    field_scale = word(scales.split()[4])
    require(field_scale > 0, "positive field scale")
    cells = [list(map(word, row.split()[2:])) for row in rows[:-1]]
    old_bulk, _ = moments((x[9], x[10], x[11:14], x[19:22]) for x in cells)
    anchor = tuple(map(word, literal["anchor"]))
    width = tuple(map(word, literal["width"]))
    params = literal["field_parameters"]
    imposed_mean = tuple(word(params["b" + k]) for k in "xyz")
    reference = tuple(word(params["v" + k]) for k in "xyz")
    rate = cross(reference, imposed_mean)
    duration = Fraction(number(literal["dt"]))
    position = anchor
    branch = line().decode("ascii").split()
    require(len(branch) == 12 and branch[0] == "BRANCH", "event branch header")
    bits, level, _, _, count, total = map(int, branch[1:7])
    expected = parent["measurements"]
    require(10 <= bits <= 20 and parent["level"] == level and count == total == expected["intervals"]
            and expected["whole_branch"] is True and expected["ticks"] == 1 << bits, "complete source clock")
    clock = 1 << bits
    records = line()
    while records.startswith(b"REJECTED_CLOCK "):
        records = line()
    peak = {tag: {key: (D(0), 0) for key in LIMITS} for tag in ("P", "H")}
    windings = {tag: set() for tag in peak}
    previous = 0
    for _ in range(count):
        interval = records.decode("ascii").split()
        require(len(interval) == 11 and interval[0] == "INTERVAL", "missing interval")
        left, right = map(int, interval[1:3])
        h = duration * (right - left) / clock
        time = duration * right / clock
        require(left == previous < right <= clock and number(interval[8]) == float(time)
                and number(interval[9]) == float(h), "actual end time and elapsed step")
        stage_rows = {}
        states = {"P": [], "H": []}
        owners = set()
        records = line()
        while records and not records.startswith((b"INTERVAL ", b"COVERAGE ")):
            if records.startswith(b"STAGE "):
                r = records.decode("ascii").split()
                require(len(r) == 22 and int(r[1]) == right and r[2] in states and r[2] not in stage_rows, "stage identity")
                x = list(map(word, r[13:22]))
                stage_rows[r[2]] = (tuple(map(int, r[5:8])), x[3:6], x[6:9], x[:3])
            elif records.startswith(b"CELL "):
                r = records.decode("ascii").split()
                require(len(r) == 49 and int(r[1]) == right and r[2] in sites and r[2] not in owners, "cell identity")
                owners.add(r[2])
                v = word(r[12])
                for tag, start in (("P", 13), ("H", 25)):
                    states[tag].append((v, word(r[start]), tuple(map(word, r[start + 1:start + 4])),
                                        tuple(map(word, r[start + 9:start + 12]))))
            else:
                require(records.startswith(b"FACE "), "unexpected trajectory record")
            records = line()
        require(owners == sites and stage_rows.keys() == states.keys(), "complete predictor and corrector")
        data = {tag: moments(values) for tag, values in states.items()}
        predicted, corrected = origins(position, old_bulk, data["P"][0], D.from_float(float(h)))
        gauge = tuple(k * D(time.numerator) / D(time.denominator) for k in rate)
        for tag, wanted in (("P", predicted), ("H", corrected)):
            row = stage_rows[tag]
            windings[tag].add(row[0])
            errors = deviations(row, wanted, gauge, data[tag][1], imposed_mean, width, anchor, field_scale)
            for key, error in errors.items():
                if peak[tag][key][1] == 0 or error > peak[tag][key][0]:
                    peak[tag][key] = (error, right)
        old_bulk, position, previous = data["H"][0], corrected, right
    coverage = records.decode("ascii").split()
    require(coverage == ["COVERAGE", str(clock), str(expected["positive_stage_incidents"]),
                         str(expected["witness_incidents"]), "1"] and previous == clock
            and not line(), "complete positive-contact trajectory")
    require(digest.hexdigest() == parent["stdout"]["raw_sha256"] == pins["stdout"]
            and nbytes == parent["stdout"]["raw_bytes"], "original uncompressed bytes")
    return {
        "passed": all(error <= LIMITS[k] for values in peak.values() for k, (error, _) in values.items()),
        "cells": len(sites), "intervals": count, "stages": 2 * count, "end_tick": clock,
        "limits": {k: str(v) for k, v in LIMITS.items()},
        "maxima": {tag: {key: {"relative": str(error), "end_tick": tick} for key, (error, tick) in values.items()}
                   for tag, values in peak.items()},
        "windings": {tag: sorted(turns) for tag, turns in windings.items()},
    }


def measure(path, expected_sha):
    raw_parent = path.read_bytes()
    require(sha(raw_parent) == expected_sha, "selected published report")
    parent = json.loads(raw_parent)
    require(parent["schema"] == "m2c-full-contact-output-v1" and parent["exposure"]["passed"] is True
            and parent["exposure"]["interior_samples"] > 0, "completed face-exposure review")
    archive = (path.parent / parent["evidence"]["file"]).read_bytes()
    require(sha(archive) == parent["evidence"]["sha256"] and len(archive) == parent["evidence"]["bytes"],
            "actual evidence archive")
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        literal = tar.extractfile("review/inputs/literal.json").read()
        pins = json.load(tar.extractfile("review/inputs/origins.json"))
        reviewed = json.load(tar.extractfile("review/outputs/review.json"))
    require(sha(literal) == pins["literal"] and reviewed["origins"] == pins
            and parent["measurements"] == reviewed["measurements"] and pins["candidate"] == parent["workflows"]["native"]
            and pins["steps"] == "full", "original geometry, branch and reviewed data")
    compressed = io.BytesIO()
    for entry in parent["stdout"]["ordered_parts"]:
        piece = (path.parent / entry["file"]).read_bytes()
        require(len(piece) == entry["bytes"] and sha(piece) == entry["sha256"], "original trajectory part")
        compressed.write(piece)
    require(compressed.tell() == parent["stdout"]["gzip_bytes"]
            and sha(compressed.getbuffer()) == parent["stdout"]["gzip_sha256"], "original compressed trajectory")
    compressed.seek(0)
    with gzip.GzipFile(fileobj=compressed) as stream, localcontext() as ctx:
        ctx.prec = 60
        result = replay(stream, json.loads(literal), parent, pins)
    return {**result, "schema": "m2c-advective-origin-review-v1", "parent": expected_sha,
            "literal": pins["literal"], "native": pins["candidate"], "raw_sha256": pins["stdout"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = measure(args.parent, args.sha256)
    with args.output.open("x") as out:
        out.write(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n")
    raise SystemExit(0 if result["passed"] else 1)
