"""judge.py GAS_FOLDER DARK_FOLDER [EPOCH] : checks stage 2 of PROTOCOL.md.

Prints one JSON object with the measured numbers and, for the last epoch, the
verdict on each registered limit. Units: Mpc/h, 10^10 solar masses/h, km/s.
"""
import json
import pathlib
import sys

import numpy as np

WIDTH, BOLTZMANN, IONIZED = 50.0, 8.2544e-3, 0.588


def read(path):
    data = np.fromfile(path, "<f8")
    a, steps, repeated, released, cells, count = data[:6]
    cells, count = int(cells), int(count)
    gas = data[6:6 + 16 * cells].reshape(cells, 16)
    dark = data[6 + 16 * cells:].reshape(count, 7)
    return dict(a=a, steps=int(steps), repeated=int(repeated), released=released,
                gas=dict(mass=gas[:, 3], momentum=gas[:, 4:7], energy=gas[:, 7],
                         place=gas[:, 12:15], volume=gas[:, 15]),
                dark=dict(mass=dark[:, 0], place=dark[:, 1:4], velocity=dark[:, 4:7]))


def mesh(place, mass, n):
    """Cloud-in-cell density contrast on n^3 points."""
    grid = np.zeros(n**3)
    x = place / WIDTH * n
    low = np.floor(x).astype(int)
    part = x - low
    for corner in range(8):
        step = np.array([corner >> 2 & 1, corner >> 1 & 1, corner & 1])
        weight = np.prod(np.where(step, part, 1 - part), axis=1) * mass
        k = (low + step) % n
        grid += np.bincount((k[:, 0] * n + k[:, 1]) * n + k[:, 2], weight, n**3)
    return grid.reshape(n, n, n) / grid.mean() - 1


def power(place, mass, n):
    """Mean power in shells one fundamental wavenumber wide, without the cloud window."""
    modes = np.fft.rfftn(mesh(place, mass, n))
    k = np.fft.fftfreq(n, 1 / n)
    kx, ky, kz = np.meshgrid(k, k, np.arange(n // 2 + 1), indexing="ij")
    window = (np.sinc(kx / n) * np.sinc(ky / n) * np.sinc(kz / n))**2
    size = np.sqrt(kx**2 + ky**2 + kz**2)
    twice = np.where((kz == 0) | (kz == n // 2), 1, 2)
    value = np.abs(modes / window)**2 * twice * WIDTH**3 / n**6
    shell = np.rint(size).astype(int).ravel()
    count = np.bincount(shell, twice.ravel())
    good = slice(1, n // 2)
    total = np.bincount(shell, value.ravel())
    middle = np.bincount(shell, (size * twice).ravel()) / count
    return middle[good] * 2 * np.pi / WIDTH, total[good] / count[good]


def halo(state):
    """The densest place of the dark matter, and the sphere of 200 times the critical density."""
    dark, gas, a = state["dark"], state["gas"], state["a"]
    n = 64
    contrast = mesh(dark["place"], dark["mass"], n)
    center = (np.array(np.unravel_index(np.argmax(contrast), contrast.shape))) * WIDTH / n
    away = lambda place, center: (place - center + WIDTH / 2) % WIDTH - WIDTH / 2
    for size in (2.0, 1.0, 0.7, 0.5, 0.35, 0.25):
        for _ in range(20):
            d = away(dark["place"], center)
            near = (d**2).sum(1) < size**2
            center = center + d[near].mean(0)
    r_dark = np.sqrt((away(dark["place"], center)**2).sum(1))
    r_gas = np.sqrt((away(gas["place"], center)**2).sum(1))
    r = np.concatenate([r_dark, r_gas])
    mass = np.concatenate([dark["mass"], gas["mass"]])
    order = np.argsort(r)
    inside = np.cumsum(mass[order])
    critical = 3 * 100.0**2 / (8 * np.pi * 43.0187083681447) * (0.308 + 0.692 * a**3)
    dense = inside / (4 / 3 * np.pi * np.maximum(r[order], 1e-9)**3) > 200 * critical
    edge = np.nonzero(dense)[0]
    if not len(edge):
        return None
    radius = r[order][edge[-1]]
    result = dict(center=center.tolist(), r200_comoving=radius, m200=inside[edge[-1]])
    if len(gas["mass"]):
        inner = r_gas < radius
        result["gas_part_over_cosmic"] = (gas["mass"][inner].sum() / inside[edge[-1]]
                                          / (0.0482 / 0.308))
        heat = gas["energy"] - 0.5 * (gas["momentum"]**2).sum(1) / gas["mass"]
        result["kelvin"] = heat[inner].sum() / a**2 / (1.5 * BOLTZMANN / IONIZED
                                                       * gas["mass"][inner].sum())
        edges = np.geomspace(0.02, 2, 11) * radius
        shells = 4 / 3 * np.pi * np.diff(edges**3)
        result["profile"] = dict(
            r=np.sqrt(edges[1:] * edges[:-1]).tolist(),
            gas=(np.histogram(r_gas, edges, weights=gas["mass"])[0] / shells).tolist(),
            dark=(np.histogram(r_dark, edges, weights=dark["mass"])[0] / shells).tolist())
    return result


def main():
    gas_folder, dark_folder = map(pathlib.Path, sys.argv[1:3])
    epoch = sys.argv[3] if len(sys.argv) > 3 else "1.0000"
    both, alone = (read(folder / f"a-{epoch}.bin") for folder in (gas_folder, dark_folder))
    side = round(len(both["dark"]["mass"]) ** (1 / 3))
    n = 4 * side
    gas, dark = both["gas"], both["dark"]
    k, p_all = power(np.concatenate([gas["place"], dark["place"]]),
                     np.concatenate([gas["mass"], dark["mass"]]), n)
    _, p_alone = power(alone["dark"]["place"], alone["dark"]["mass"], n)
    _, p_gas = power(gas["place"], gas["mass"], n)
    _, p_dark = power(dark["place"], dark["mass"], n)
    rows = np.loadtxt(gas_folder / "history.tsv", ndmin=2)
    row = rows[np.argmin(abs(rows[:, 0] - both["a"]))]
    first = rows[0]
    left = lambda r: r[3] + r[4] + r[5] + r[7]
    coarse = k < 0.25 * np.pi * side / WIDTH
    large = k < 0.4
    heat = gas["energy"] - 0.5 * (gas["momentum"]**2).sum(1) / gas["mass"]
    kelvin = heat / gas["mass"] / both["a"]**2 / (1.5 * BOLTZMANN / IONIZED)
    checks = dict(
        energy_open_over_kinetic=(abs(left(row) - left(first)) / row[5], 0.02),
        momentum=(row[9], 1e-6),
        gas_mass_change=(abs(row[8] / first[8] - 1), 1e-10),
        all_matter_power_vs_dark_alone=(abs(p_all / p_alone - 1)[coarse].max(), 0.02),
        gas_power_vs_dark_large_waves=(abs(p_gas / p_dark - 1)[large].max(), 0.05))
    print(json.dumps(dict(
        a=both["a"], side=side, steps=[both["steps"], alone["steps"]], repeated=both["repeated"],
        checks={name: dict(value=float(value), limit=limit, passed=bool(value <= limit))
                for name, (value, limit) in checks.items()},
        kelvin_mass_weighted=float((kelvin * gas["mass"]).sum() / gas["mass"].sum()),
        kelvin_median=float(np.median(kelvin)),
        warm_part=float(gas["mass"][kelvin > 1e5].sum() / gas["mass"].sum()),
        cell_mass_over_mean=[float(gas["mass"].min() / gas["mass"].mean()),
                             float(gas["mass"].max() / gas["mass"].mean())],
        k=k.tolist(), power_all=p_all.tolist(), power_dark_alone=p_alone.tolist(),
        power_gas=p_gas.tolist(), power_dark=p_dark.tolist(),
        halo=halo(both), halo_dark_alone=halo(alone)), indent=1))


if __name__ == "__main__":
    main()
