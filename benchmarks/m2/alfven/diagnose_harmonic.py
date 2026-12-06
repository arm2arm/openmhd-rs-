"""Fit the recorded C02 fields to the independently checked Alfvén mode."""

import argparse
import gzip
import io
import json
import math
from pathlib import Path

from evolution_inputs import COMPACT_CELL_AVERAGES, FACE_RECONSTRUCTIONS, boost_velocity, evolution_profile, require, sha
from oblique_wave import AMPLITUDE, E1, E2, GUIDE
from review_evolution import RawLines, header, snapshot_header
from review_initial import LOCAL_LIMIT, number


def dot(left, right):
    return math.fsum(a * b for a, b in zip(left, right))


def transverse(field):
    return complex(dot(field, E2), dot(field, E1))


def fit(rows):
    """Complex volume-weighted least squares and the remaining vector RMS."""
    weight = math.fsum(v * abs(ref) ** 2 for v, _, ref, _ in rows)
    require(weight > 0 and math.isfinite(weight), "nonzero reference harmonic")
    products = [v * field * ref.conjugate() for v, field, ref, _ in rows]
    ratio = complex(math.fsum(z.real for z in products), math.fsum(z.imag for z in products)) / weight
    residual = math.fsum(v * (abs(field - ratio * ref) ** 2 + axis_error**2)
                         for v, field, ref, axis_error in rows)
    return dict(in_phase=ratio.real, quadrature=ratio.imag, amplitude_ratio=abs(ratio),
                phase_radians=math.atan2(ratio.imag, ratio.real),
                relative_residual_rms=math.sqrt(residual / weight))


def measure_snapshot(stream, measured, reference_velocity):
    step = measured["step"]
    snapshot_header(stream.line(), step, measured["cells"], measured["time"])
    rows = {name: [] for name in ("magnetic", "potential", "velocity")}
    previous = b""
    errors = []
    line = stream.line()
    while line.startswith(b"CELL "):
        words = line.split()
        require(len(words) == 40 and words[1] > previous, "ordered measured cell")
        previous = words[1]
        z = list(map(number, words[5:]))
        volume = z[6]
        require(volume > 0 and z[7] > 0 and z[21] > 0, "positive measured volume and masses")
        mhd = (
            (z[16:19], z[26:29], GUIDE),
            (z[12:15], z[29:32], (0., 0., 0.)),
            ([q / z[7] for q in z[8:11]], [q / z[21] for q in z[22:25]], reference_velocity),
        )
        for field_rows, (field, ref, base) in zip(rows.values(), mhd):
            centered = [a - b for a, b in zip(field, base)]
            reference = [a - b for a, b in zip(ref, base)]
            axis = dot([a - b for a, b in zip(field, ref)], GUIDE)
            field_rows.append((volume, transverse(centered), transverse(reference), axis))
        errors.append(volume * math.dist(z[16:19], z[26:29]))
        line = stream.line()
        while line.startswith(b"POLYGON "):
            require(line.split(None, 2)[1] == previous, "same polygon owner")
            line = stream.line()
    require(line.split() == [b"END_SNAPSHOT", str(step).encode()]
            and len(errors) == measured["cells"], "closed measured snapshot")
    current = math.fsum(errors) / (measured["volume"] * AMPLITUDE)
    # The independent replay bound each of the three exported reference components.
    require(abs(current - measured["B_L1_over_amplitude"]) <= 4 * LOCAL_LIMIT / AMPLITUDE,
            "magnetic L1 agrees with the independent measurement")
    return {name: fit(values) for name, values in rows.items()}


def consume_stages(stream, case, steps):
    fallbacks = 0
    uses_face_traces = evolution_profile(case) in FACE_RECONSTRUCTIONS
    for step in range(1, steps + 1):
        index = str(step).encode()
        for label in (b"predictor", b"corrector"):
            require(stream.line().split()[:3] == [b"STAGE", index, label], "ordered original stage rows")
        if uses_face_traces:
            row = stream.line().split()
            require(len(row) == 4 and row[:2] == [b"FACE_RECONSTRUCTION", index]
                    and all(word.isdigit() for word in row[2:]), "matching face reconstruction counts")
            fallbacks += sum(map(int, row[2:]))
    return fallbacks


def fit_period(native, case, prior, observed):
    parallel = {"travelling": 0, "standing": 1}[case["wave"]]
    stream = RawLines(native)
    header(stream.line(), case, parallel)
    reference_velocity = [parallel * guide + shift for guide, shift in zip(GUIDE, boost_velocity(case))]
    initial = measure_snapshot(stream, prior["initial"], reference_velocity)
    steps = prior["final"]["step"]
    require(type(steps) is int and steps > 0 and prior["heun_stages"] == 2 * steps, "complete original stage inventory")
    fallbacks = consume_stages(stream, case, steps)
    require(fallbacks == prior["extrema"].get("quadratic_face_fallbacks", 0), "independently reviewed fallback count")
    final = measure_snapshot(stream, prior["final"], reference_velocity)
    stream.finish(observed)
    return dict(initial=initial, final=final)


def measure(packet):
    origins = json.loads((packet / "origins.json").read_bytes())
    reviewed = (packet / "review.json").read_bytes()
    result = (packet / "native-result.json").read_bytes()
    require(sha(reviewed) == origins["review_sha256"] and sha(result) == origins["native_result_sha256"],
            "frozen native and independent reports")
    prior, observed = json.loads(reviewed), json.loads(result)
    case = prior["case"]
    require(prior["schema"] == "m2c-full-period-wave-v1" and prior["passed"] is True
            and prior["workflow"] == origins["native"] != origins["reviewer"]
            and prior["raw_sha256"] == observed["stdout_sha256"] == origins["raw_stdout_sha256"]
            and prior["native_result_sha256"] == origins["native_result_sha256"]
            and observed["case"] == case and observed["returncode"] == 0 and observed["timed_out"] is False,
            "same independently reviewed full-period run")
    with gzip.open(packet / "native.gz", "rb") as native:
        fitted = fit_period(native, case, prior, observed)
    return dict(schema="m2c-alfven-harmonic-diagnostic-v1", origins=origins, case=case,
                **fitted)


def control():
    rows = [(v, 0.5j * ref, ref, 0.25) for v, ref in ((0.25, 1 + 0j), (0.75, -1j))]
    result = fit(rows)
    require(result == dict(in_phase=0., quadrature=.5, amplitude_ratio=.5,
                           phase_radians=math.pi / 2, relative_residual_rms=.25),
            "known phase rotation, attenuation, longitudinal residual and unequal weights")
    rows = b"STAGE 1 predictor\nSTAGE 1 corrector\n"
    case = {"face_reconstruction": COMPACT_CELL_AVERAGES}
    require(consume_stages(RawLines(io.BytesIO(rows)), {}, 1) == 0, "limited-linear stage rows")
    require(consume_stages(RawLines(io.BytesIO(rows + b"FACE_RECONSTRUCTION 1 1 2\n")), case, 1) == 3,
            "compact face reconstruction follows both stage rows")
    try:
        consume_stages(RawLines(io.BytesIO(rows + b"FACE_RECONSTRUCTION 2 0 0\n")), case, 1)
    except ValueError as error:
        require(str(error) == "matching face reconstruction counts", "wrong reason for rejecting face counts")
    else:
        raise ValueError("unmatched face counts escaped the harmonic control")
    return dict(passed=True, control=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--control", action="store_true")
    opts = parser.parse_args()
    result = control() if opts.control else measure(opts.packet)
    with opts.output.open("x", encoding="utf-8") as file:
        json.dump(result, file, sort_keys=True, indent=2, allow_nan=False)
        file.write("\n")


if __name__ == "__main__":
    main()
