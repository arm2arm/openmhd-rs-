"""Replay the three-cap evidence and supplementary vertical-component records."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import tarfile

import numpy as np

from joint import TOL
from m2c_reduce_localized_refinement import DIVERGENCES, require
from review import decode
from run_case import BACKGROUND, CUBIC, original
from verify_witness import verify


def verify_component(v, field, record):
    z = field[:, 2]
    dz = abs(z - BACKGROUND[2])
    require(sha256(z.astype("<f8").tobytes()).hexdigest() == record["z_sha256"]
            and abs(float(np.sqrt(np.average(dz**2, weights=v))) - record["rms"]) <= TOL
            and float(np.max(dz)) == record["maximum"], "vertical field component")


def review(directory, program=None):
    # The two-cap reader also verifies the third signed diagnostic and flag.
    result = verify(directory, program)
    for family, record in result["families"].items():
        with tarfile.open(CUBIC) as archive:
            control, arrays = original(archive, f"cases/{family}-n16-shared-cubic-compact-metric")
        require(control["observations_sha256"] == record["cubic_sha256"], "baseline component source")
        with tarfile.open(directory / (family + ".tar.gz")) as archive:
            raw = archive.extractfile("witness-native.bin").read()
        b, q = decode(raw, record["delivered"]["output"], 16)
        v = arrays["volume"]
        verify_component(v, arrays["field"], record["z_component"]["baseline"])
        verify_component(v, b, record["z_component"]["witness"])
        rms = np.sqrt(np.average(q**2, weights=v, axis=0))
        below = all(value < record["caps"][op] for value, op in zip(rms, DIVERGENCES))
        decision = record["decision"]
        passed = below and decision["conservative_change"] <= 0
        require(passed == record["all_three_and_l1"]
                == (decision["witnessed"] and decision["limited_below_cap"]), "all three RMS caps and L1")
    result["both_meet_all_three_and_l1"] = all(row["all_three_and_l1"] for row in result["families"].values())
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--program", type=Path, help="optionally rerun the Rust observer on both fields")
    args = parser.parse_args()
    binary = args.program.resolve(strict=True) if args.program else None
    print(json.dumps(review(args.directory, binary), sort_keys=True, indent=2, allow_nan=False))
