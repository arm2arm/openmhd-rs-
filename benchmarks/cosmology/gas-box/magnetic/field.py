#!/usr/bin/env python3
"""The magnetic field of a box, over its seed. See PROTOCOL.md.

    field.py OUT.json SEED STATE...

STATE is `a-N.NNNN.bin` of `cosmic-box gas-magnetic`, with `b-N.NNNN.bin` next to it, or a snapshot of AREPO.
SEED is the comoving seed field in gauss. The field of `cosmic-box` is in h gauss, so its seed is SEED too, in h gauss.
"""
import json
import pathlib
import sys

import h5py
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "arepo")]
import compare  # noqa: E402
from judge import WIDTH, halo, read  # noqa: E402

# Overdensity of the gas.
EDGES = 10.0 ** np.arange(-1.5, 4.1, 0.5)
# Gauss for a field in units of 10^10 solar masses/h, Mpc/h and km/s, over h.
UNIT = np.sqrt(1.989e43 * 1e10 / 3.085678e24**3)


def ours(path, seed):
    state = read(path)
    field = np.fromfile(path.with_name(path.name.replace("a-", "b-")), "<f8").reshape(-1, 3)
    return state, field / seed


def arepo(path, seed):
    state = compare.arepo(path)
    with h5py.File(path) as file:
        hubble, gas = file["Header"].attrs["HubbleParam"], file["PartType0"]
        # Comoving, in the Gaussian system.
        field = gas["MagneticField"][:] * UNIT * hubble / seed
        size = (gas["Masses"][:] / gas["Density"][:]) ** (1 / 3)
        divergence = np.abs(gas["MagneticFieldDivergence"][:]) * size * UNIT * hubble / seed
    return state, field, divergence


def middle(values, weights):
    """Values below which lie 16%, 50% and 84% of the weight."""
    order = np.argsort(values)
    sums = np.cumsum(weights[order])
    return [float(values[order][np.searchsorted(sums, part * sums[-1])]) for part in (0.16, 0.5, 0.84)]


def measure(state, field, divergence=None):
    gas = state["gas"]
    size, volume, mass = np.sqrt((field**2).sum(1)), gas["volume"], gas["mass"]
    over = mass / volume / (mass.sum() / WIDTH**3)
    out = dict(a=state["a"], cells=len(mass),
               volume_mean=float((size * volume).sum() / volume.sum()),
               volume_rms=float(np.sqrt((size**2 * volume).sum() / volume.sum())),
               mass_mean=float((size * mass).sum() / mass.sum()), peak=float(size.max()), bins=[])
    for low, high in zip(EDGES[:-1], EDGES[1:]):
        here = (over >= low) & (over < high)
        if here.sum() >= 20:
            row = dict(over=[float(low), float(high)], cells=int(here.sum()), volume=float(volume[here].sum() / volume.sum()),
                       field=middle(size[here], mass[here]))
            out["bins"].append(row)
    if divergence is not None:
        out["divergence"] = float((divergence * volume).sum() / (size * volume).sum())
    found = halo(state)
    apart = (gas["place"] - np.array(found["center"]) + 0.5 * WIDTH) % WIDTH - 0.5 * WIDTH
    inside = np.sqrt((apart**2).sum(1)) < found["r200_comoving"]
    out["halo"] = dict(m200=found["m200"], r200=found["r200_comoving"], cells=int(inside.sum()),
                       mass_mean=float((size * mass)[inside].sum() / mass[inside].sum()),
                       volume_rms=float(np.sqrt((size**2 * volume)[inside].sum() / volume[inside].sum())))
    return out


def main():
    seed, rows = float(sys.argv[2]), {}
    for name in sys.argv[3:]:
        path = pathlib.Path(name)
        found = arepo(path, seed) if path.suffix == ".hdf5" else ours(path, seed)
        rows[f"{path.parent.name}/{path.name}"] = row = measure(*found)
        print(path.parent.name, path.name, " ".join(f"{k} {row[k]:.3g}" for k in ("volume_mean", "volume_rms", "mass_mean", "peak")),
              "halo", " ".join(f"{k} {v:.3g}" for k, v in row["halo"].items()))
        for b in row["bins"]:
            print(f"   {b['over'][0]:9.3g} to {b['over'][1]:9.3g}  {b['cells']:7d} cells  " + " ".join(f"{x:.3g}" for x in b["field"]))
    pathlib.Path(sys.argv[1]).write_text(json.dumps(rows, indent=1) + "\n")


if __name__ == "__main__":
    main()
