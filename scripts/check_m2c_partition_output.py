"""Inspect the native records of the fixed, 128-step energy quadrature controls."""

import argparse
import gzip
import hashlib
import json
import math
from itertools import product
from pathlib import Path


def read_records(path):
    with gzip.open(path, "rb") as stream:
        raw = stream.read()
    shapes = {b"ENERGY_STATE": 13, b"ENERGY_RK4_STAGE": 6, b"ENERGY_BIN": 5}
    seen = {tag: set() for tag in shapes}
    for line in raw.splitlines():
        tag, *words = line.split()
        values = [float(w) for w in words]
        if (
            tag not in shapes
            or len(values) != shapes[tag]
            or not all(map(math.isfinite, values))
        ):
            raise ValueError("unknown or incomplete energy record")
        step = values[0]
        if tag == b"ENERGY_STATE":
            if values[1] != step / 128:
                raise ValueError("invalid endpoint time")
            key = (step, values[2])
        elif tag == b"ENERGY_RK4_STAGE":
            if values[1] != step / 4096:
                raise ValueError("invalid stage time")
            key = step
        else:
            key = (step, values[1])
        if key in seen[tag]:
            raise ValueError("duplicate energy record")
        seen[tag].add(key)
    if seen[b"ENERGY_STATE"] != set(product(range(5), range(64))):
        raise ValueError("incomplete endpoints")
    if seen[b"ENERGY_RK4_STAGE"] != set(range(1, 129)):
        raise ValueError("incomplete RK4 stages")
    if seen[b"ENERGY_BIN"] != set(product(range(1, 5), range(64))):
        raise ValueError("incomplete cell transfer bins")
    return raw


def compare(original, legacy, balanced):
    try:
        read_records(original)
    except ValueError as error:
        if str(error) != "incomplete cell transfer bins":
            raise
    else:
        raise ValueError("expected original missing-bin control to fail")
    a = read_records(legacy)
    b = read_records(balanced)
    if a != b:
        raise ValueError("fixed-mesh reference records differ")
    return {
        "schema": "m2c-fixed-energy-output-v1",
        "passed": True,
        "owners": 64,
        "bins": 4,
        "states": 320,
        "stages": 128,
        "transfer_rows": 256,
        "original_rejection": "incomplete cell transfer bins",
        "common_stdout_sha256": hashlib.sha256(a).hexdigest(),
        "compressed_inputs": {
            "original": hashlib.sha256(original.read_bytes()).hexdigest(),
            "legacy": hashlib.sha256(legacy.read_bytes()).hexdigest(),
            "balanced": hashlib.sha256(balanced.read_bytes()).hexdigest(),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "legacy", "balanced", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = compare(args.original, args.legacy, args.balanced)
    args.output.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
