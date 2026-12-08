"""Independent F02 cell-average intervals on the C03 Cartesian cells.

The C03 field-advection fixture projects its initial field onto the midpoint of
the F02 interval at time zero. The same evaluator encloses the translated
analytic field on the final cells. Run with ``benchmarks/m2/advection``,
``benchmarks/m2/alfven`` and ``reana`` on ``PYTHONPATH``.
"""

import argparse
import hashlib
import json
import struct
from pathlib import Path

import numpy as np

from m2c_compact_mesh import cell_fields

SCHEMA = "openmhd-c03-f02-targets-v1"
FIELDS = ("sphere", "tube_z")
WIDTH = 1.0e-7


def require(condition, message):
    if not condition:
        raise ValueError(message)


def owner(index):
    return f"{303:016x}{index:016x}"


def cartesian_mesh(n):
    """The registered C03 Cartesian cells in the mesh-sampler face format."""
    require(n in (8, 16, 32, 64), "registered C03 resolution")
    h = 1.0 / n
    index = np.arange(n**3)
    ijk = np.stack((index % n, index // n % n, index // n**2), axis=1)
    generators = (ijk + 0.5) * h
    parts = {key: [] for key in ("left", "right", "normal", "face", "image")}
    for axis in range(3):
        neighbour = ijk.copy()
        neighbour[:, axis] += 1
        wrapped = neighbour[:, axis] == n
        neighbour[:, axis] %= n
        normal = np.zeros((n**3, 3))
        normal[:, axis] = 1.0
        face = generators.copy()
        face[:, axis] += h / 2
        image = np.zeros((n**3, 3))
        image[wrapped, axis] = 1.0
        parts["left"].append(index)
        parts["right"].append(neighbour[:, 0] + n * neighbour[:, 1] + n * n * neighbour[:, 2])
        parts["normal"].append(normal)
        parts["face"].append(face)
        parts["image"].append(image)
    mesh = {key: np.concatenate(value) for key, value in parts.items()}
    mesh.update(area=np.full(3 * n**3, h * h), vol=np.full(n**3, h**3), generators=generators)
    return mesh


def intervals(field, n, time, chart_shift=(0.0, 0.0, 0.0)):
    """Enclose the cell-average field of each canonical cell (rest-frame chart shift allowed)."""
    require(field in FIELDS, "registered C03 advected field")
    lower, upper, info = cell_fields(n, cartesian_mesh(n), True, field, time, chart_shift, width=WIDTH)
    require(lower.shape == upper.shape == (n**3, 3) and np.all(lower <= upper)
            and float(np.max(upper - lower)) <= WIDTH, "complete F02 enclosures within the registered width")
    return lower, upper, info


def target_text(field, n, lower, upper):
    middle = (lower + upper) / 2
    require(np.all(lower <= middle) and np.all(middle <= upper), "midpoint inside each enclosure")
    rows = [f"{SCHEMA} {field} {n}"]
    for i, value in enumerate(middle):
        words = " ".join(f"{struct.unpack('<Q', struct.pack('<d', float(x)))[0]:016x}" for x in value)
        rows.append(f"CELL {owner(i)} {words}")
    rows.append(f"END {n**3}")
    return ("\n".join(rows) + "\n").encode("ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("field", choices=FIELDS)
    parser.add_argument("n", type=int)
    parser.add_argument("output", type=Path, help="new directory for targets.txt and targets.json")
    args = parser.parse_args()
    lower, upper, info = intervals(args.field, args.n, 0)
    body = target_text(args.field, args.n, lower, upper)
    args.output.mkdir()
    (args.output / "targets.txt").write_bytes(body)
    record = dict(schema=SCHEMA + "-record", field=args.field, n=args.n, time=0, absolute_width=WIDTH,
                  targets_sha256=hashlib.sha256(body).hexdigest(), evaluator=info,
                  maximum_midpoint_magnitude=float(np.max(np.abs((lower + upper) / 2))))
    with (args.output / "targets.json").open("x") as stream:
        json.dump(record, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
