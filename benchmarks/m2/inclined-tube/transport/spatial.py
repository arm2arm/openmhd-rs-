"""Exploratory spatial breakdown of actual fixed-grid vector errors."""
import argparse
import json
import lzma
from pathlib import Path

import numpy as np

from compare import HERE, VECTOR
from measure import SCALE, frame, require, sha


def read_fields(path, run):
    n = run["n"]
    require(run["motion"] == "fixed" and run["factor"] == 1, "fixed primary only")
    require(sha(path.read_bytes()) == run["archive_sha256"], "passive archive")
    with lzma.open(path, "rb") as f:
        require(f.readline() == f"TUBE_A1 {n} fixed 1 {run['stop']}\n".encode(), "header")
        fields = []
        for row in run["history"]:
            vectors, digest = frame(f, row["step"], 2*n**3)
            require(digest == row["frame_sha256"], "passive frame")
            fields.append(np.asarray(vectors).reshape(-1, 9)[:, :6])
        require(not f.read(1), "trailing data")
    return fields


def align(vectors, n, shift):
    # Bring each final state to its initial owner in x-fastest order.
    return np.roll(vectors.reshape(2*n, n, n, 3), (-2*shift, -shift, -shift),
                   axis=(0, 1, 2)).reshape(-1, 3)


def pixels(n):
    # The projected x coordinate in periods is (2i+k+1.5)/(2N).
    k, j, i = np.indices((2*n, n, n)).reshape(3, -1)
    column = (2*i + k + 1 + n) % (2*n)
    row = (j + n//2) % n
    return row, column


def radial(path, run):
    fields = read_fields(path, run)
    n = run["n"]
    last = run["history"][-1]
    shift, remainder = divmod(last["step"], 64)
    require(not remainder, "whole-cell shift")
    reference = fields[0][:, 3:]
    difference = align(fields[-1][:, 3:], n, shift)-reference
    error = np.linalg.norm(difference, axis=1)/SCALE
    relative = np.sqrt(np.sum(difference**2)/np.sum(reference**2))
    require(abs(error.mean()-last[VECTOR]) < 1e-11 and
            abs(relative-last["relative_rms_b"]) < 1e-11, "translation norms")
    row, col = pixels(n)
    radius = np.hypot((col+.5-n)/(n*np.sqrt(5.)), (row+.5-n/2)/n)
    bins = np.searchsorted([.1, .2, .4], radius, side="right")
    result = {}
    for i, key in enumerate(("axis", "interior", "rim", "exterior")):
        selected = error[bins == i]
        result[key] = dict(count=int(selected.size), mean=float(selected.mean()),
                           maximum=float(selected.max()),
                           squared_error_fraction=float(np.sum(selected**2)/np.sum(error**2)))
    result["max_abs_ay"] = max(float(np.max(abs(a[:, 1]))) for a in fields)
    result["max_abs_2ax_plus_az"] = max(float(np.max(abs(2*a[:, 0]+a[:, 2]))) for a in fields)
    result["max_abs_2bz_minus_bx"] = max(float(np.max(abs(2*a[:, 5]-a[:, 3]))) for a in fields)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    args = parser.parse_args()
    cases = json.loads((HERE/"runs.json").read_bytes())["cases"]
    output = {key: radial(args.raw/r["name"]/"states.bin.xz", r["progress"])
              for key, r in cases.items() if key.startswith(("full-", "fixed-"))}
    print(json.dumps(output, indent=2, allow_nan=False, sort_keys=True))
