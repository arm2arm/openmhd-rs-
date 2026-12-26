"""Heights of the gas and dust layers from the pictures of disc runs, against Eq. 12 of Rendon Restrepo et al. (2025).

usage: layers.py NAME FOLDER START END STOKES OUTPUT    add a window to OUTPUT/layers.tsv and gas.tsv
       layers.py --test                           a layer with a known answer

PROTOCOL.md describes the measurement. Needs NumPy.
"""
import sys
from pathlib import Path

import numpy as np

from profiles import HIGH, STEP, fit, ratio, rms

COLUMNS = ("run start end stokes pictures gas_height dust_height ratio cell middle sound w2 stopping xi2").split()
MIDDLE = 0.729149  # MIDDLE: first density in the middle plane, for Q = 1.


def picture(path):
    raw = path.read_bytes()
    count, time = int(np.frombuffer(raw, "<u8", 1)[0]), float(np.frombuffer(raw, "<f8", 1, 8)[0])
    return time, np.frombuffer(raw, "<f4", 10 * count, 16).reshape(count, 10).astype(float)


def layers(place, size, mass):
    """The mass in each layer, with each cell spread evenly over its size."""
    edges = np.linspace(0, HIGH, round(HIGH / STEP) + 1)
    low = np.clip(place - size / 2, 0, HIGH)
    high = np.clip(place + size / 2, 0, HIGH)
    order = np.zeros(len(edges))
    for i, edge in enumerate(edges):
        order[i] = (mass * np.clip((edge - low) / (high - low), 0, 1)).sum()
    return np.diff(order)


def measure(cells):
    """Sums over all pictures: the two layers and the means weighted with mass."""
    place, mass, density, pressure, w = cells[:, 2], cells[:, 3], cells[:, 4], cells[:, 5], cells[:, 8]
    volume = mass / density
    dust, size = cells[:, 9] * volume, np.cbrt(volume)
    return (layers(place, size, mass), layers(place, size, dust), (mass * np.sqrt(pressure / density)).sum() / mass.sum(),
            (mass * w**2).sum() / mass.sum(), (dust * size).sum() / dust.sum())


def run(folder, start, end, stokes):
    parts, times = [], []
    for path in sorted(Path(folder).glob("snap-*.bin")):
        time, cells = picture(path)
        if start - 0.01 <= time <= end + 0.01:
            parts.append(measure(cells))
            times.append(time)
            area = cells[:, 3].sum()
    expected = np.arange(start, end + 1, 2)
    if len(times) != len(expected) or not np.allclose(times, expected, rtol=0, atol=0.01):
        raise ValueError(f"{folder}: expected one snapshot every 2 from {start} through {end}")
    gas, dust = (np.mean([p[i] for p in parts], axis=0) for i in (0, 1))
    sound, square, size = (float(np.mean([p[i] for p in parts])) for i in (2, 3, 4))
    # The surface density of the gas is 0.9976, so this turns mass per layer into density.
    middle = 0.5 * (gas[len(gas) // 2 - 1] + gas[len(gas) // 2]) / area * 0.9976 / STEP
    stopping = stokes * MIDDLE / (middle * sound)
    wanted = rms(dust) / rms(gas)
    return [len(parts), rms(gas), rms(dust), wanted, size, middle, sound, square, stopping, fit(gas, wanted)], gas


def test():
    z = (np.arange(60) + 0.5) * STEP - HIGH / 2
    gas = np.exp(-(z**2) / 2 / 0.6**2)
    for square in (0.1, 1.0, 10.0):
        found = fit(gas, ratio(gas, square))
        print(f"ξ² {square}: found {found:.4f}, heights {ratio(gas, square):.4f}, Eq. 35 gives {1 / np.sqrt(1 + square):.4f}")
        assert abs(found / square - 1) < 1e-6
    # A cell of size 0.4 over four layers.
    assert np.allclose(layers(np.array([3.0]), np.array([0.4]), np.array([1.0]))[28:32], 0.25)


if __name__ == "__main__":
    if sys.argv[1] == "--test":
        test()
    else:
        name, folder, *numbers, output = sys.argv[1:]
        row, gas = run(folder, *map(float, numbers))
        here = Path(output)
        here.mkdir(exist_ok=True, parents=True)
        table = here / "layers.tsv"
        if table.exists() and any(line.split()[:2] == [name, numbers[0]] for line in table.read_text().splitlines()):
            raise ValueError("this window is already in the output table")
        if not table.exists():
            table.write_text("\t".join(COLUMNS) + "\n")
        with open(table, "a") as file:
            file.write("\t".join([name, *numbers] + [f"{v:.6g}" for v in row]) + "\n")
        if float(numbers[0]) == 100:
            with open(here / "gas.tsv", "a") as file:
                file.write(name + "\t" + " ".join(f"{v:.6g}" for v in gas) + "\n")
