#!/usr/bin/env python3
"""Compare the initial disturbance carried by the shear with the two radial sampling bands."""
from tables import KEYS, ROOT, VERSIONS, measured

# The four phases in examples/magnetic-disc.rs. Horizontal coordinates
# are in box widths. The seed changes the phase but never the wavenumber.
MODES = ((1, 1, 1), (1, -2, -1), (2, 1, -2), (0, 1, 2))


def radial(mode, time):
    mx, my, _ = mode
    return mx + 1.5 * time * my


def crossing(mode, n):
    """First time that the unsampled radial wavenumber reaches +/-N."""
    mx, my, _ = mode
    return (n * (1 if my > 0 else -1) - mx) / (1.5 * my)


def table():
    print("| Initial mode | Radial index at Ωt = 10 | First crossing at N = 12 | First crossing at N = 16 |")
    print("| --- | ---: | ---: | ---: |")
    for mode in MODES:
        print(f"| {mode} | {radial(mode, 10):g} | {crossing(mode, 12):.3f} | {crossing(mode, 16):.3f} |")
    print()
    print("| Method | N | Peak times | Most radial cells per wavelength at either peak | Largest y fraction at Ωt = 10 |")
    print("| --- | ---: | ---: | ---: | ---: |")
    for version in VERSIONS:
        data = measured(ROOT / "rows" / version)
        for n in (12, 16):
            runs = [data[k] for k in KEYS if int(k[1:3]) == n]
            times = [max(rows[:80], key=lambda r: r["energy"])["time"] for rows in runs]
            largest = max(2*n / abs(radial(mode, t)) for mode in MODES for t in times)
            fraction = max(rows[40]["y_fraction"] for rows in runs)
            print(f"| {version} | {n} | {times[0]:.2f}, {times[1]:.2f} | {largest:.3f} | {fraction:.3g} |")


if __name__ == "__main__":
    table()
