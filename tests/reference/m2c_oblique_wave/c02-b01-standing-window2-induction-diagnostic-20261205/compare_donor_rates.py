"""Reduce saved native donor probes for the B01 standing-wave checkpoint pair."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct


AMPLITUDE = 0.1
OWNERS = 512
RATE_NAMES = ("geometry", "raw", "correction", "target", "directional_raw", "directional_correction",
              "directional_target")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def pin(body):
    return dict(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())


def numbers(words):
    values = tuple(struct.unpack(">d", bytes.fromhex(word.decode("ascii")))[0] for word in words)
    require(all(map(math.isfinite, values)), "finite binary64 observations")
    return values


def parse(path, job, location, limiter):
    label = f"{job}-{location}"
    receipt = json.loads((path / f"{label}.json").read_bytes())
    raw = (path / f"{label}.stdout").read_bytes()
    errors = (path / f"{label}.stderr").read_bytes()
    require(receipt["returncode"] == 0 and pin(raw) == receipt["stdout"] and pin(errors) == receipt["stderr"]
            and not errors and receipt["workflow"] == f"slurm/{job}" and receipt["location"] == location,
            "exact successful original-checkpoint probe receipt")
    rows = iter(map(bytes.split, raw.splitlines()))
    schema = b"m2c-b01-potential-limiter-rates-v1" if limiter else b"m2c-b01-induction-rates-v1"
    require(next(rows) == [schema, str(OWNERS).encode(), b"4"], "probe header")
    tag, original, directional, *words = next(rows)
    require(tag == b"STATE" and len(words) == 6, "exact accepted time and two solves")
    when, old_residual, new_residual, *boost = numbers(words)
    require(max(old_residual, new_residual) <= 1e-11, "both stage residuals")
    state = dict(time=when, boost=boost, original=[int(original), old_residual],
                 directional=[int(directional), new_residual])
    cells = {}
    for _ in range(OWNERS):
        tag, owner, x, y, z, *flags = next(rows)
        require(tag == b"RATE" and owner not in cells and len(flags) == 22, "one ordered rate vector per owner")
        volume, *values = numbers(flags)
        require(volume > 0, "positive cell volume")
        rates = dict(zip(RATE_NAMES, (tuple(values[k:k+3]) for k in range(0, len(values), 3))))
        for label, raw_rate, correction in (
            ("realized", "raw", "correction"),
            ("directional_realized", "directional_raw", "directional_correction"),
        ):
            rates[label] = tuple(map(math.fsum, zip(rates["geometry"], rates[raw_rate], rates[correction])))
        require(math.dist(rates["target"], rates["directional_target"]) <= 2e-14,
                "reordered sums preserve the actual finite-volume target")
        cells[owner] = ((int(x), int(y), int(z)), volume, rates)

    donors = {}
    closed = False
    for row in rows:
        if row == [b"END"]:
            closed = True
            break
        tag, owner, lo, hi, x, y, z, forward, *data = row
        require(tag == b"DONOR" and owner in (lo, hi) and len(data) == 5 + limiter, "one observed face incidence")
        # A canonical image acts on wrapped coordinates. Convert it to the
        # corresponding image between the retained lifted generators.
        index = tuple(i + l - r for i, l, r in zip((int(x), int(y), int(z)), cells[lo][0], cells[hi][0]))
        key = owner, lo, hi, index, forward
        require(key not in donors, "unique incidence in the lifted chart")
        donors[key] = numbers(data)
    require(closed and next(rows, None) is None and raw.endswith(b"\n"), "closed probe")
    return cells, donors, state, receipt


def compare(directory, location, limiter):
    base, donors_a, a, ra = parse(directory, "550", location, limiter)
    moved, donors_b, b, rb = parse(directory, "551", location, limiter)
    require(a["time"] == b["time"] and a["boost"] == [0, 0, 0] and b["boost"] == [2, -1, 0.5]
            and base.keys() == moved.keys() and ra["binary"] == rb["binary"], "exact paired checkpoints")
    total = math.fsum(cell[1] for cell in base.values())
    measures = (*RATE_NAMES, "realized", "directional_realized")
    rates = {
        name: math.fsum(cell[1] * math.dist(cell[2][name], moved[o][2][name]) for o, cell in base.items())
        / (total * AMPLITUDE)
        for name in measures
    }
    flips = {}
    for key in donors_a.keys() & donors_b.keys():
        old, new = donors_a[key], donors_b[key]
        if (old[0] < 0) != (new[0] < 0):
            # The same two candidate trace values would exchange roles at
            # the geometric sign change. These products bound the scale
            # on either frozen operator before applying its curl.
            flips[key] = max(abs(row[1]) * math.hypot(*row[2:5]) for row in (old, new))
    largest_flips = []
    for key, bound in sorted(flips.items(), key=lambda row: (-row[1], row[0]))[:5]:
        owner, lo, hi, image, forward = key
        largest_flips.append(dict(
            owner=owner.decode(), lo=lo.decode(), hi=hi.decode(), image=image, forward=int(forward),
            centroid_contraction=[donors_a[key][0], donors_b[key][0]],
            directional_rate_weight=[donors_a[key][1], donors_b[key][1]],
            maximum_weighted_trace_jump=bound,
        ))
    unique = donors_a.keys() - donors_b.keys(), donors_b.keys() - donors_a.keys()
    result = dict(location=location, frames=[a, b], executions=[ra, rb], rates_over_wave_amplitude=rates,
                  common_donor_rows=len(donors_a.keys() & donors_b.keys()),
                  unique_donor_rows=list(map(len, unique)),
                  geometric_donor_flips=len(flips), largest_geometric_donor_flips=largest_flips)
    if limiter:
        result["maximum_unmatched_face_area"] = [
            max((donors[key][-1] for key in keys), default=0.0) for donors, keys in zip((donors_a, donors_b), unique)
        ]
        result["rates_over_wave_amplitude"] = {
            key.replace("directional_", "resolved_limiter_"): value for key, value in rates.items()
        }
        for frame in result["frames"]:
            frame["resolved_limiter"] = frame.pop("directional")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outputs", type=Path)
    parser.add_argument("--limiter", action="store_true")
    args = parser.parse_args()
    schema = ("m2c-b01-potential-limiter-checkpoint-diagnostic-v1" if args.limiter
              else "m2c-b01-directional-donor-checkpoint-diagnostic-v1")
    print(json.dumps(dict(schema=schema,
                          pairs=[compare(args.outputs, location, args.limiter) for location in ("initial", "final")]),
                     indent=2, sort_keys=True))
