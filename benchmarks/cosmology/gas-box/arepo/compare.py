"""compare.py OUT.json STATE.bin SNAPSHOT.hdf5 : the two codes at z = 0, with the limits of PROTOCOL.md.

STATE.bin comes from cosmic-box and SNAPSHOT.hdf5 from AREPO. Units: Mpc/h, 10^10 solar masses/h, km/s.
"""
import json
import pathlib
import sys

import h5py
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from judge import BOLTZMANN, IONIZED, WIDTH, halo, power, read  # noqa: E402


def arepo(path):
    """A snapshot of AREPO in the form that judge.read gives."""
    with h5py.File(path) as file:
        a = float(file["Header"].attrs["Time"])
        gas, dark = file["PartType0"], file["PartType1"]
        mass, speed = gas["Masses"][:], gas["Velocities"][:] * a**1.5
        heat = gas["InternalEnergy"][:] * a**2
        # AREPO shifts the box at random while it runs. It takes the shift out of the sites, but not out of the centres.
        sites = gas["Coordinates"][:]
        away = lambda x: (x + 0.5 * WIDTH) % WIDTH - 0.5 * WIDTH
        apart = away(gas["CenterOfMass"][:] - sites)
        shift = np.median(apart, 0)
        shift += away(apart - shift).mean(0)
        place = (sites + away(apart - shift)) % WIDTH
        table = file["Header"].attrs["MassTable"][1]
        many = len(dark["Coordinates"])
        dark = dict(mass=dark["Masses"][:] if "Masses" in dark else np.full(many, table),
                    place=dark["Coordinates"][:] % WIDTH, velocity=dark["Velocities"][:] * a**1.5)
        gas = dict(mass=mass, momentum=mass[:, None] * speed, energy=mass * (heat + 0.5 * (speed**2).sum(1)),
                   place=place, volume=mass / gas["Density"][:])
    return dict(a=a, gas=gas, dark=dark)


def halos(dark):
    """Sizes of the groups of dark matter particles that lie within 0.2 mean spacings of each other."""
    count = len(dark["mass"])
    link = 0.2 * WIDTH / round(count ** (1 / 3))
    pairs = cKDTree(dark["place"] % WIDTH, boxsize=WIDTH).query_pairs(link, output_type="ndarray")
    graph = coo_matrix((np.ones(len(pairs), bool), pairs.T), (count, count))
    return np.sort(np.bincount(connected_components(graph, False)[1]))[::-1]


def measure(state):
    gas, dark = state["gas"], state["dark"]
    side = round(len(dark["mass"]) ** (1 / 3))
    n = 4 * side
    k, both = power(np.concatenate([gas["place"], dark["place"]]), np.concatenate([gas["mass"], dark["mass"]]), n)
    heat = gas["energy"] - 0.5 * (gas["momentum"]**2).sum(1) / gas["mass"]
    kelvin = heat / gas["mass"] / state["a"]**2 / (1.5 * BOLTZMANN / IONIZED)
    sizes = halos(dark)
    mean = gas["mass"].sum() / side**3
    return dict(
        a=state["a"], side=side, cells=len(gas["mass"]), gas_mass=float(gas["mass"].sum()),
        k=k.tolist(), power_all=both.tolist(), power_gas=power(gas["place"], gas["mass"], n)[1].tolist(),
        power_dark=power(dark["place"], dark["mass"], n)[1].tolist(),
        halo=halo(state), halos=int((sizes >= 100).sum()), largest=sizes[:10].tolist(),
        kelvin_mean=float((kelvin * gas["mass"]).sum() / gas["mass"].sum()), kelvin_median=float(np.median(kelvin)),
        warm_part=float(gas["mass"][kelvin > 1e5].sum() / gas["mass"].sum()),
        cell_mass_over_mean=[float(gas["mass"].min() / mean), float(gas["mass"].max() / mean)],
        phase=np.histogram2d(np.log10(gas["mass"] / gas["volume"] / (gas["mass"].sum() / WIDTH**3)),
                             np.log10(np.maximum(kelvin, 1e-3)), [np.arange(-2, 5.1, 0.5), np.arange(-1, 8.6, 0.5)],
                             weights=gas["mass"] / gas["mass"].sum())[0].round(6).tolist())


def main():
    ours, theirs = measure(read(sys.argv[2])), measure(arepo(sys.argv[3]))
    if ours["side"] != theirs["side"] or abs(ours["a"] - 1) > 1e-6 or abs(theirs["a"] - 1) > 1e-6:
        raise SystemExit("the two states do not belong together")
    k = np.array(ours["k"])
    apart = lambda name: np.abs(np.array(theirs[name]) / np.array(ours[name]) - 1)
    inside = lambda name: abs(theirs["halo"][name] / ours["halo"][name] - 1)
    checks = dict(
        power_all=(apart("power_all")[k < 0.25 * np.pi * ours["side"] / WIDTH].max(), 0.02),
        power_gas=(apart("power_gas")[k < 0.4].max(), 0.05),
        halo_mass=(inside("m200"), 0.05),
        halo_gas=(inside("gas_part_over_cosmic"), 0.05),
        halo_kelvin=(inside("kelvin"), 0.1),
        kelvin_mean=(apart("kelvin_mean"), 0.1),
        halos=(apart("halos"), 0.1))
    checks = {name: dict(value=float(v), limit=limit, passed=bool(v <= limit)) for name, (v, limit) in checks.items()}
    pathlib.Path(sys.argv[1]).write_text(json.dumps(dict(checks=checks, ours=ours, arepo=theirs), indent=1) + "\n")
    for name, c in checks.items():
        print(f"{name:12s} {c['value']:.4f} limit {c['limit']} {'pass' if c['passed'] else 'FAIL'}")


if __name__ == "__main__":
    main()
