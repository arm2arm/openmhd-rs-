#!/usr/bin/env python3
"""Stream one signed cloud ledger at the registered common endpoint, using fixed cuboids."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct

from check_surface import Grid, LIMIT, link_stdout, read_case, require
from spin import diagnostics, seed


RUNS = ((8, 16), (8, 32), (16, 32))
NAMES = ("plus-gravity", "minus-gravity", "plus-control", "minus-control")


def experiment(name, n, steps):
    require(name in NAMES and (n, steps) in RUNS, "unregistered spin grid or clock")
    return Grid(n, steps, 1 / (8 * steps), cube=True)


class NativeLedger:
    """Hash the exact input bytes as they are consumed, before ASCII decoding."""
    def __init__(self, stream):
        self.stream = stream
        self.digest = sha256()

    def readline(self):
        raw = self.stream.readline(4096)
        require(len(raw) < 4096, "oversized face ledger record")
        self.digest.update(raw)
        return raw.decode("ascii")

    def read(self, count):
        # The reader asks for one trailing byte to establish EOF after END.
        raw = self.stream.read(count)
        self.digest.update(raw)
        return raw.decode("ascii")


def fluid_digest(values):
    """ID-order binary64 masses, momenta, energies and fields, excluding accelerations."""
    digest = sha256()
    for conserved, field in values:
        digest.update(struct.pack(">8d", *conserved, *field))
    return digest.hexdigest()


def describe_regions(result, grid):
    for name, row in result["regions"].items():
        region = grid.regions[name]
        row["cells"] = len(region)
        row["boundary_faces"] = sum((lo in region) != (hi in region) for lo, hi, *_ in grid.faces)
        for endpoint in ("initial", "final"):
            state = row[endpoint]
            mass, lz = state["conserved"][0], state["angular"][2]
            state.update(mass=mass, lz=lz, specific_lz=lz / mass)


def reduce_case(name, n, steps, log, faces):
    grid = experiment(name, n, steps)
    spin, case = name.split("-")
    sign = 1 if spin == "plus" else -1
    with faces.open("rb") as stream:
        ledger = NativeLedger(stream)
        result, values = read_case(ledger, case, grid=grid, spin=spin,
                                   seed_check=lambda i, cell: seed(i, cell, sign, grid))
    lines = link_stdout(log, name, result, prefix="spin")
    failed = diagnostics(result, lines, sign, name, grid)
    scalars = result["measured"]
    fixed = dict(box_length=1., gamma=5/3, pressure=0.1, background_density=1.,
                 density_amplitude=2., blob_radius=3/8, core_radius=3/16,
                 gravitational_constant=1., scale_factor=1.)
    require(all(scalars.get(key) == value for key, value in fixed.items()), "wrong cloud parameters")
    require(all(scalars[key] >= 0. for key in ("div_cell_ls_rms", "div_face_mean_rms",
                                                "div_face_limited_rms")), "negative divergence RMS")
    describe_regions(result, grid)
    result.update(schema="blob-spin-grid-v1", name=name, side=n, steps=steps,
                  dt=grid.dt, time=steps * grid.dt, cells=n**3, faces_per_step=len(grid.faces),
                  sha256=ledger.digest.hexdigest(), initial_sha256=fluid_digest(values),
                  limit=LIMIT, seed_absolute_limit=1e-14, stdout_relative_limit=1e-12,
                  exposure_relative_limit=1e-12, passed=not failed, failed=failed)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=NAMES)
    parser.add_argument("side", type=int)
    parser.add_argument("steps", type=int)
    parser.add_argument("stdout", type=Path)
    parser.add_argument("faces", type=Path)
    args = parser.parse_args()
    output = reduce_case(args.name, args.side, args.steps, args.stdout, args.faces)
    print(json.dumps(output, sort_keys=True, separators=(",", ":"), allow_nan=False))
    raise SystemExit(int(not output["passed"]))
