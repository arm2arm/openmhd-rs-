"""Measure the initial harmonic rate of each coupled induction term."""

import argparse
import gzip
import json
import math
from pathlib import Path

from diagnose_harmonic import dot, fit, transverse
from evolution_inputs import FACE_RECONSTRUCTIONS, evolution_profile, require, sha, velocity_words
from oblique_wave import END, GUIDE, K, LENGTH
from review_evolution import RawLines, header, snapshot_header
from review_initial import number


TERMS = ("geometry", "raw", "correction", "target")


def rate_fit(rows):
    estimate = fit(rows)
    return dict(amplitude_rate=estimate["in_phase"], phase_rate=estimate["quadrature"],
                residual_rate_rms=estimate["relative_residual_rms"])


def initial_cells(stream, prior):
    """Keep the original cell words, including both field values."""
    snapshot_header(stream.line(), 0, prior["initial"]["cells"], 0.)
    row = stream.line()
    seen = 0
    while row.startswith(b"CELL "):
        words = row.split()
        require(len(words) == 40, "original measured cell record")
        owner, values = words[1], words[5:]
        seen += 1
        yield owner, [values[6], *values[:3], *values[16:19], *values[26:29]]
        row = stream.line()
        while row.startswith(b"POLYGON "):
            require(row.split(None, 2)[1] == owner, "original polygon owner")
            row = stream.line()
    require(row.split() == [b"END_SNAPSHOT", b"0"] and seen == prior["initial"]["cells"],
            "closed original initial snapshot")


def measure_rates(stream, original, case, prior, parallel, *, check_initial=None):
    owners = prior["initial"]["cells"]
    profile = evolution_profile(case)
    quadratic = profile in FACE_RECONSTRUCTIONS
    tag = (b"m2c-oblique-induction-" + profile.encode() if quadratic
           else b"m2c-oblique-induction-rates-v1")
    require(stream.line().split() == [tag,
            case["wave"].capitalize().encode(), str(owners).encode(), str(case["threads"]).encode()],
            "same selected wave, thread count and owner count")
    solve = stream.line().split()
    require(len(solve) == 5 and solve[0] == b"SCALES", "initial induction solve receipt")
    iterations = int(solve[1])
    start, rhs, residual = map(number, solve[2:])
    require(start == 0. and iterations >= 0 and rhs >= 0. and 0 <= residual <= 1e-9,
            "initial state and verified screening solve")
    coverage = {}
    if quadratic:
        row = stream.line().split()
        require(len(row) == 2 and row[0] == b"FACE_RECONSTRUCTION" and row[1].isdigit(),
                "initial quadratic reconstruction fallback count")
        coverage["quadratic_face_fallbacks"] = int(row[1])

    details = {term: [] for term in (*TERMS, "total")}
    for owner, expected in initial_cells(original, prior):
        row = stream.line().split()
        require(len(row) == 24 and row[:2] == [b"RATE_CELL", owner],
                "bit-identical initial owner, geometry and magnetic values")
        if check_initial is None:
            require(row[2:12] == expected, "bit-identical initial owner, geometry and magnetic values")
        else:
            check_initial(row[2:12], expected)
        volume, _, _, _, x, y, z, _, _, _ = map(number, row[2:12])
        baseline = transverse([a - b for a, b in zip((x, y, z), GUIDE)])
        values = list(map(number, row[12:]))
        rates = [tuple(values[i:i+3]) for i in range(0, len(values), 3)]
        rates.append(tuple(map(math.fsum, zip(*rates[:3]))))
        require(volume > 0., "positive original cell volume")
        for rows, value in zip(details.values(), rates):
            rows.append((volume, transverse(value), baseline, dot(value, GUIDE)))
    measured = {term: rate_fit(rows) for term, rows in details.items()}
    motion = tuple(map(float, velocity_words(case["motion"], (0., 0., 0.)).split()))
    ideal_phase_rate = math.tau * (LENGTH * (1 - parallel) + dot(K, motion))
    return dict(terms=measured, analytic_phase_rate=ideal_phase_rate,
                period=END, solver=dict(iterations=iterations, rhs_norm=rhs, residual=residual),
                initial_cells_reproduced=owners, **coverage)


def measure(packet):
    def verified(name):
        raw = (packet / name).read_bytes()
        require(sha(raw) == pins["records"][name], "acquired " + name)
        return json.loads(raw)

    pins = json.loads((packet / "origins.json").read_bytes())
    old = verified("original-result.json")
    old_review = verified("original-review.json")
    observe = verified("diagnostic-result.json")
    case = observe["case"]
    profile = evolution_profile(case)
    require(profile is None or profile in FACE_RECONSTRUCTIONS,
            "registered initial diagnostic reconstruction")
    if profile in FACE_RECONSTRUCTIONS:
        mode = "induction-" + profile
        probe = "initial_quadratic_face_reconstruction"
    else:
        mode, probe = "induction-rates", "initial_induction"
    compare = old_review["case"]
    require(old_review["schema"] == "m2c-full-period-wave-v1" and old_review["passed"] is True
            and old_review["workflow"] == pins["original"] != pins["diagnostic"]
            and old_review["raw_sha256"] == old["stdout_sha256"]
            and old_review["native_result_sha256"] == pins["records"]["original-result.json"]
            and old["case"] == compare and old["returncode"] == 0 and old["timed_out"] is False,
            "separately reviewed original full-period run")
    require(observe["returncode"] == 0 and observe["timed_out"] is False
            and case["probe"] == probe
            and case["original"] == old_review["workflow"] and case["source"] == pins["source"]
            and case["args"] == [mode, case["wave"], "catalog.txt", str(case["threads"])]
            and all(case[k] == compare[k] for k in ("wave", "motion", "mesh", "threads", "n", "catalog_sha256"))
            and case["mesh"] == "regular" and case["n"] == 16 and case["motion"] in ("fixed", "rigid"),
            "matched initial induction diagnostic")
    parallel = {"travelling": 0, "standing": 1}[case["wave"]]
    with gzip.open(packet / "original.gz", "rb") as old_data, gzip.open(packet / "diagnostic.gz", "rb") as rate_data:
        original, stream = RawLines(old_data), RawLines(rate_data)
        header(original.line(), compare, parallel)
        result = measure_rates(stream, original, case, old_review, parallel)
        stream.finish(observe)
        while original.line():
            pass
        original.finish(old)
    return dict(schema="m2c-c02-initial-induction-rate-review-v1", origins=pins, case=case, **result)


def control():
    rows = [(v, complex(-.5, 2) * mode, mode, .25) for v, mode in ((.25, 1 + 0j), (.75, -1j))]
    result = rate_fit(rows)
    require(result == dict(amplitude_rate=-.5, phase_rate=2., residual_rate_rms=.25),
            "known growth, rotation, residual and volume weighting")
    return dict(passed=True, control=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--control", action="store_true")
    args = parser.parse_args()
    result = control() if args.control else measure(args.packet)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(result, file, sort_keys=True, indent=2, allow_nan=False)
        file.write("\n")


if __name__ == "__main__":
    main()
