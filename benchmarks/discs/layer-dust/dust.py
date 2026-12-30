#!/usr/bin/env python3
"""How high the grains of a layered disc reach. See PROTOCOL.md.

    dust.py OUT.json FIRST LAST FOLDER...

Each folder is named NX-NZ and has the `dust.bin` of `layer-turbulence` with grains of the sizes STOKES.
Averages are over the times from FIRST to LAST.
"""
import json
import sys
from pathlib import Path

import numpy as np

STOKES = [1 / 6, 1 / 15, 1 / 60, 1 / 150, 1 / 600]
TOP = 3.0
GAS, GRAINS = 5, 4


def read(path, planes):
    """Times, and by time, plane and column the means of the gas and of each kind of grains."""
    width = planes * (GAS + GRAINS * len(STOKES))
    rows = np.fromfile(path, np.dtype([("t", "<f8"), ("x", "<f4", (planes, width // planes))]))
    # A run that was stopped by force writes some records again.
    times, last = np.unique(rows["t"][::-1], return_index=True)
    rows = rows["x"][::-1][last].astype(float)
    grains = rows[:, :, GAS:].reshape(len(times), planes, len(STOKES), GRAINS)
    return times, rows[:, :, :GAS], np.moveaxis(grains, 2, 1)


def height(layer, dz):
    """Where the mean of both sides has fallen to exp(-1/2) of its value next to the midplane."""
    half = len(layer) // 2
    side = 0.5 * (layer[half:] + layer[:half][::-1])
    fall = np.log(side / side[0])
    k = int(np.argmax(fall <= -0.5))
    if k == 0:
        return float("nan")
    part = (-0.5 - fall[k - 1]) / (fall[k] - fall[k - 1])
    return dz * (k - 0.5 + part)


def measure(folder, first, last):
    nx, planes = (int(word) for word in Path(folder).name.split("-")[:2])
    times, gas, grains = read(Path(folder) / "dust.bin", planes)
    dz = 2 * TOP / planes
    z = (np.arange(planes) + 0.5) * dz - TOP
    here = (times >= first) & (times <= last)
    if times[-1] < last:
        raise SystemExit(f"{folder} ends at {times[-1]}")
    density = gas[here, :, 0].mean(0)
    middle = slice(planes // 2 - 1, planes // 2 + 1)
    tall = np.array([height(row, dz) for row in gas[here, :, 0]])
    out = dict(name=Path(folder).name, columns=nx, planes=planes, first=first, last=last, records=int(here.sum()),
               gas=dict(height=float(tall.mean()), of_mean=height(density, dz), middle=float(gas[here][:, middle, 1].mean()),
                        radial=float(np.sqrt(gas[here][:, middle, 2].mean())), vertical=float(np.sqrt(gas[here][:, middle, 3].mean()))),
               grains=[])
    for k, stokes in enumerate(STOKES):
        rows = grains[:, k]
        mass = rows[:, :, 0].sum(1)
        low = np.array([height(row, dz) for row in rows[here, :, 0]])
        ratio = low / tall
        layer = rows[here, :, 0].mean(0)
        # The turbulent flux against the slope of the mean mixture, next to the midplane.
        flux = (rows[here, :, 2] - rows[here, :, 0] * rows[here, :, 1]).mean(0)
        slope = density * np.gradient(layer / density, dz)
        near = np.abs(z) < out["gas"]["height"]
        out["grains"].append(dict(
            stokes=stokes, ratio=float(ratio.mean()), spread=float(ratio.std()), of_mean=height(layer, dz) / out["gas"]["of_mean"],
            halves=[float(part.mean()) for part in np.array_split(ratio, 2)], diffusion=float(-(flux * slope)[near].sum() / (slope**2)[near].sum()),
            densest=float(rows[here, :, 3].max()), mass=float(np.abs(mass / mass[0] - 1).max())))
    return out


def main():
    first, last = (float(word) for word in sys.argv[2:4])
    runs = [measure(folder, first, last) for folder in sys.argv[4:]]
    Path(sys.argv[1]).write_text(json.dumps(runs, indent=1) + "\n")
    for run in runs:
        print(run["name"], " ".join(f"{k} {v:.4g}" for k, v in run["gas"].items()))
        for g in run["grains"]:
            print(f"  St {g['stokes']:.4f}  Hd/Hg {g['ratio']:.3f} +- {g['spread']:.3f}  halves {g['halves'][0]:.3f} {g['halves'][1]:.3f}"
                  f"  of the mean {g['of_mean']:.3f}  Dz {g['diffusion']:.4f}  densest {g['densest']:.2g}  mass {g['mass']:.1e}")


if __name__ == "__main__":
    main()
