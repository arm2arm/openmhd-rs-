"""start.py STATE.bin ICS.hdf5 : turns the first state of cosmic-box into initial conditions for AREPO.

STATE.bin is a-0.0156.bin of any gas box. Lengths stay in comoving Mpc/h, masses in 10^10 solar masses/h and speeds in km/s.
`cosmic-box` stores u = a^2 dx/dt and a^2 times the heat per mass. AREPO reads sqrt(a) dx/dt and the heat per mass.
"""
import sys

import h5py
import numpy as np

WIDTH, MATTER, BARYONS, HUBBLE = 50.0, 0.308, 0.0482, 0.678


def main():
    data = np.fromfile(sys.argv[1], "<f8")
    a, cells, count = data[0], int(data[4]), int(data[5])
    if abs(a * 64 - 1) > 1e-12:
        raise SystemExit("this is not the first state")
    gas = data[6:6 + 16 * cells].reshape(cells, 16)
    dark = data[6 + 16 * cells:].reshape(count, 7)
    flow = gas[:, 4:7] / gas[:, 3:4]
    heat = (gas[:, 7] / gas[:, 3] - 0.5 * (flow**2).sum(1)) / a**2
    if heat.min() <= 0:
        raise SystemExit("a cell without heat")
    with h5py.File(sys.argv[2], "w") as out:
        head = out.create_group("Header").attrs
        number = np.array([cells, count, 0, 0, 0, 0], np.int32)
        head["NumPart_ThisFile"] = number
        head["NumPart_Total"] = number.astype(np.uint32)
        head["NumPart_Total_HighWord"] = np.zeros(6, np.uint32)
        head["MassTable"] = np.zeros(6)
        head["Time"], head["Redshift"], head["BoxSize"] = a, 1 / a - 1, WIDTH
        head["NumFilesPerSnapshot"] = 1
        head["Omega0"], head["OmegaB"], head["OmegaLambda"], head["HubbleParam"] = MATTER, BARYONS, 1 - MATTER, HUBBLE
        for name in ("Flag_Sfr", "Flag_Cooling", "Flag_StellarAge", "Flag_Metals", "Flag_Feedback"):
            head[name] = 0
        head["Flag_DoublePrecision"] = 1
        first = 1
        for kind, place, mass, speed in ((0, gas[:, :3], gas[:, 3], flow), (1, dark[:, 1:4], dark[:, 0], dark[:, 4:7])):
            part = out.create_group(f"PartType{kind}")
            part["Coordinates"] = place
            part["Velocities"] = speed / a**1.5
            part["Masses"] = mass
            part["ParticleIDs"] = np.arange(first, first + len(mass), dtype=np.uint32)
            first += len(mass)
        out["PartType0/InternalEnergy"] = heat
    print(f"a = {a}, {cells} cells, {count} particles, mass {gas[:, 3].sum() + dark[:, 0].sum():.6e}, "
          f"heat per mass {heat.min():.4f} to {heat.max():.4f}")


if __name__ == "__main__":
    main()
