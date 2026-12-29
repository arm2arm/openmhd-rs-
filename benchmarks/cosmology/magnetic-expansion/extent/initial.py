#!/usr/bin/env python3
"""Recompute both initial defect fractions from the assembled matrix probes."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from extent import receipt, require, scale, unique

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "screen"))
import compare


def review(directory):
    source = (directory / "provenance.json").read_bytes()
    meta = json.loads(source, object_pairs_hook=unique)
    binary = meta["binaries"]["mhd_vector_pot"]
    old, legacy = compare.prerequisites()
    results = {}
    for key, (n, side) in compare.CASES.items():
        name = key.replace("strip", "extent_initial")
        controls = {}
        for case in (key, name):
            raw = (directory / (case + ".txt")).read_bytes()
            test = compare.PREFIX + case
            receipt(meta["runs"][case], binary, test, raw)
            controls[case] = raw
        volume = compare.strip(key, controls[key], old[key.replace("strip", "alfven_initial_rate")])
        first, screen = compare.records(controls[name], compare.PREFIX + name)
        require(first == compare.records(controls[key], compare.PREFIX + key)[0],
                name + " changed unscreened operator or target")
        nx, ny, width, mult, predicted, observed, bias, residual = compare.values(screen, "SCREEN", 8)
        expected = scale("extent", n, side)
        shift = expected * volume["diagonal"]
        theory = (shift / (volume["eigenvalue"] + shift))**2
        measured = (bias - volume["target"]) / (volume["raw"] - volume["target"])
        require((nx, ny, width) == (n, side, side) and abs(mult - expected) <= 1e-14
                and 0 <= residual <= 1e-9 and abs(theory - predicted) <= 1e-9
                and abs(measured - observed) <= 1e-9 and abs(theory - measured) <= 1e-9
                and abs(predicted - observed) <= 1e-9, name + " initial response")
        native = volume["by_source_side"][str(side)]
        results[key] = dict(volume=native, extent=dict(scale=mult, bias=bias, measured=measured,
                            theory=theory, residual=residual, difference=measured-theory),
                            raw=volume["raw"], target=volume["target"], diagonal=volume["diagonal"],
                            eigenvalue=volume["eigenvalue"], extent_minus_volume=bias-native["bias"])
    wide = {method: results["strip_32_wide"][method]["bias"] - results["strip_32"][method]["bias"]
            for method in ("volume", "extent")}
    return dict(cases=results, wide_minus_narrow=wide, legacy=legacy, binary=binary,
                manifest=sha256(source).hexdigest(), revision=meta["revision"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("rows", type=Path)
    try:
        print(json.dumps(review(cli.parse_args().rows), indent=2, sort_keys=True, allow_nan=False))
    except (OSError, KeyError, TypeError, IndexError, ArithmeticError, ValueError) as error:
        cli.exit(2, f"invalid initial observations: {error}\n")
