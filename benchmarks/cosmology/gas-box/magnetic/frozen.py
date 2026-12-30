#!/usr/bin/env python3
"""The field that a uniform seed along z becomes if it is frozen into the dark matter. See README.md.

    frozen.py OUT.json FIRST.hdf5 LAST.hdf5

Both are snapshots of one AREPO run. FIRST has the particles on their lattice. Where the sheet of the dark matter has not
folded, the field over its seed is F z / det F, with F the change of the present place x with the place q on the lattice.
"""
import json
import pathlib
import sys

import h5py
import numpy as np

EDGES = 10.0 ** np.arange(-1.5, 0.6, 0.5)


def dark(path):
    with h5py.File(path) as file:
        part, width = file["PartType1"], float(file["Header"].attrs["BoxSize"])
        order = np.argsort(part["ParticleIDs"][:])
        return part["ParticleIDs"][:][order], part["Coordinates"][:].astype(float)[order], width


def main():
    (names, first, width), (same, last, _) = dark(sys.argv[2]), dark(sys.argv[3])
    side = round(len(first) ** (1 / 3))
    step = width / side
    phase = np.angle(np.exp(2j * np.pi * first / step).mean(0)) / (2 * np.pi)
    site = np.rint(first / step - phase).astype(int) % side
    site = (site[:, 0] * side + site[:, 1]) * side + site[:, 2]
    if (names != same).any() or len(np.unique(site)) != len(site):
        raise SystemExit("the first state is no lattice")
    place = np.empty_like(last)
    place[site] = last
    place = place.reshape(side, side, side, 3)
    change = np.empty((side, side, side, 3, 3))
    for axis in range(3):
        apart = np.roll(place, -1, axis) - np.roll(place, 1, axis)
        change[..., axis] = ((apart + width / 2) % width - width / 2) / (2 * step)
    volume = np.linalg.det(change)
    field, over = np.sqrt((change[..., 2] ** 2).sum(-1)) / np.abs(volume), 1 / np.abs(volume)
    rows = []
    for low, high in zip(EDGES[:-1], EDGES[1:]):
        here = (over >= low) & (over < high) & (volume > 0)
        rows.append(dict(over=[float(low), float(high)], places=int(here.sum()),
                         field=[float(x) for x in np.percentile(field[here], [16, 50, 84])]))
        print(f"{low:7.3g} to {high:5.3g} {here.sum():7d} places  " + " ".join(f"{x:.3f}" for x in rows[-1]["field"]))
    pathlib.Path(sys.argv[1]).write_text(json.dumps(rows, indent=1) + "\n")


if __name__ == "__main__":
    main()
