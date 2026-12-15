"""Validate the four-width symbol before evaluating the shorter alternatives."""

import argparse
import hashlib
from itertools import product
import json
import math
from pathlib import Path
import struct

from oblique_wave import AMPLITUDE, GUIDE, K
from split_symbol import RADII, SIZES, curl, modes, physical, require, response


LIMIT = 2.e-11
SUMMARY = "2729996b37bbefe2a7f5d6611545e9b2000c45debd3d645b6fb1b3d2570f3768"


def opening(raw, arm, record):
    require(hashlib.sha256(raw).hexdigest() == record["raw_sha256"] and len(raw) == record["native_bytes"],
            "registered raw stream")
    rows = []
    for line in raw.splitlines():
        if line == b"END_SNAPSHOT 0":
            return opening_errors(rows, arm, RADII[0])
        if line.startswith(b"CELL "):
            rows.append(line)
    raise ValueError("missing opening terminator")


def opening_errors(rows, arm, radius):
    d, _, target, states = modes(8, radius)
    potential = states[arm]
    field = curl(d, potential)
    errors = dict(potential=0., magnetic=0., target=0.)
    centres = set()
    for line in rows:
        row = line.split()
        require(len(row) == 40 and row[0] == b"CELL" and row[2:5] == [b"0"]*3, "opening row")
        z = struct.unpack(">35d", bytes.fromhex(b"".join(row[5:]).decode("ascii")))
        require(all(map(math.isfinite, z)), "finite exported state")
        point = z[:3]
        require(point not in centres, "unique centroid")
        centres.add(point)
        phase = math.fsum(k*x for k, x in zip(K, point))
        for key, mode, start in (("potential", potential, 12), ("magnetic", field, 16), ("target", target, 26)):
            want = physical(mode, phase)
            for i, v in enumerate(want):
                value = v if key == "potential" else GUIDE[i]+v
                errors[key] = max(errors[key], abs(z[start+i]-value))
    require(centres == set(product([i/16 for i in range(1, 16, 2)], repeat=3)), "complete opening grid")
    require(max(errors.values()) <= LIMIT, "symbol and native opening disagree " + repr(errors))
    return errors


def measure(directory, summary):
    raw = summary.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == SUMMARY, "matched-pilot digest")
    source = json.loads(raw)
    baseline = response(8, RADII[0])
    checks = {}
    for pair, row in source["pairs"].items():
        for arm in ("original", "projected"):
            key = f"{arm}-{pair}"
            checks[key] = opening((directory/key/"stdout.raw").read_bytes(), arm, row[arm])
            diff = abs(baseline["responses"][arm]["L1_over_amplitude"]-row[arm]["initial"]["B_L1_over_amplitude"])
            require(diff <= LIMIT, "initial L1 reproduction")
            checks[key]["L1_over_amplitude"] = diff
    require(len(checks) == 12, "complete matched comparison")
    return dict(schema="m2c-cartesian-opening-symbol-v1", source=source["source"], stage="initial",
                summary_sha256=SUMMARY, checks=checks, passed=True, whole_C02=False,
                predictions=[response(n, r) for n in SIZES for r in RADII])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("directory", "summary", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = measure(args.directory, args.summary)
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
