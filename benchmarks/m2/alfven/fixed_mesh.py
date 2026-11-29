"""Materialize the registered fixed C02 catalogs. Run with PYTHONPATH=scripts."""
import argparse
from fractions import Fraction
import hashlib
from itertools import product
import json
from pathlib import Path
import struct

from galaxy_geometry3_general_fixtures import SEED, coordinates


def build_catalog(n, shape, retained=None):
    if n not in (8, 16, 32, 64) or shape not in ("regular", "jitter"):
        raise ValueError("unsupported C02 size or mesh")
    if retained is not None and (n != 8 or shape != "jitter"):
        raise ValueError("the retained G02 catalog is specific to jitter8")
    h = [Fraction(2 * i + 1, 2 * n) for i in range(n)]
    points = product(h, repeat=3) if shape == "regular" else coordinates(f"jitter{n}")
    old = None if retained is None else json.loads(retained)["generators"]
    if old is not None and len(old) != n**3:
        raise ValueError("retained G02 owner count")
    lines = ["domain periodic 0 0 0 1 1 1"]
    for i, point in enumerate(points):
        owner = f"{73:016x}{i:016x}"
        position = [float(x) for x in point]
        if old is not None:
            words = [struct.pack(">d", x).hex() for x in position]
            if old[i] != {"id": owner, "position_bits": words, "winding": [0, 0, 0]}:
                raise ValueError(f"retained G02 generator mismatch at {owner}")
        values = " ".join(format(x, ".17g") for x in position)
        lines.append(f"cell {owner} {values} 0 0 0 0 0 0 0")
    if len(lines) != n**3 + 1:
        raise ValueError("incomplete generator catalog")
    return ("\n".join(lines) + "\n").encode("ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("n", type=int)
    parser.add_argument("shape", choices=("regular", "jitter"))
    parser.add_argument("catalog", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--g02-input", type=Path)
    args = parser.parse_args()
    original = args.g02_input.read_bytes() if args.g02_input else None
    catalog = build_catalog(args.n, args.shape, original)
    receipt = {
        "schema": "m2c-fixed-wave-generators-v1",
        "mesh": args.shape,
        "n": args.n,
        "owners": args.n**3,
        "seed": SEED if args.shape == "jitter" else None,
        "jitter_spacing_fraction": "3/20" if args.shape == "jitter" else "0",
        "g02_input_sha256": hashlib.sha256(original).hexdigest() if original is not None else None,
        "catalog_bytes": len(catalog),
        "catalog_sha256": hashlib.sha256(catalog).hexdigest(),
    }
    with args.catalog.open("xb") as out:
        out.write(catalog)
    with args.receipt.open("x") as out:
        out.write(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
