"""masses.py STATE.bin... : the mean mass of the cells by the density of their gas, for rule 3 of PROTOCOL.md."""
import json
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from judge import BOLTZMANN, IONIZED, WIDTH, read  # noqa: E402

STEP = 0.5


def masses(state):
    gas = state["gas"]
    mass, mean = gas["mass"], gas["mass"].mean()
    density = mass / gas["volume"] / (mass.sum() / WIDTH**3)
    heat = gas["energy"] - 0.5 * (gas["momentum"]**2).sum(1) / mass
    kelvin = heat / state["a"]**2 / (1.5 * BOLTZMANN / IONIZED)
    bins = np.floor(np.log10(density) / STEP).astype(int)
    rows = []
    for k in np.unique(bins):
        here = bins == k
        rows.append(dict(density=10.0 ** (STEP * k), share=float(mass[here].sum() / mass.sum()),
                         mass=float(mass[here].mean() / mean), kelvin=float(kelvin[here].sum() / mass[here].sum())))
    return rows


if __name__ == "__main__":
    for path in sys.argv[1:]:
        rows = masses(read(path))
        full = [row["mass"] for row in rows if row["share"] >= 0.01]
        print(json.dumps(dict(state=path, rows=rows, least=min(full), most=max(full),
                              passed=bool(min(full) >= 0.5 and max(full) <= 2.0)), indent=1))
