#!/usr/bin/env python3
"""Regenerate the extrema from the recorded measurements, including the initial states."""
from pathlib import Path
import sys

from check import LINEAR, PILOTS, read, require


def histories(root, full=False):
    for case, n, seed in PILOTS:
        key = ("m" if case == "turbulent" else "h") + f"{n}s{seed}.txt"
        pilot, _ = read(root / "pilots" / key, case, n, seed, 0, 10)
        if full:
            extension, _ = read(root / "extensions" / key, case, n, seed, 10, 60)
            require(pilot[-1] == extension[0], "different data at restart")
            pilot.extend(extension[1:])
        yield key[:-4], pilot


def table(left, right, headings):
    print("| Recorded quantity | " + " | ".join(headings) + " |")
    print("| --- | ---: | ---: |")
    for title, fields in [
        ("Lowest density", "rho_min"), ("Lowest pressure", "p_min"),
        ("Largest local field magnitude", "field_max"), ("Largest RMS cleaning scalar", "phi_rms"),
        ("Centred divergence times h", "centred"), ("Peak face divergence times h", "face"),
        ("Relative RMS face diagnostic", "face_rms"),
        ("Largest budget residual", "mass px py pz total"), ("Mean field error", "mean_error"),
        ("Net gravitational impulse", "net_gravity"), ("Gravity work identity residual", "gravity_balance"),
        ("Gravitational work", "gravity_work"), ("Heat removed", "cooled"),
        ("Radial boundary work", "seam"), ("Orbital work", "orbit"),
    ]:
        select = min if fields.endswith("_min") else max
        values = [select(abs(row[k]) for k in fields.split() for row in rows) for rows in (left, right)]
        print(f"| {title} | {values[0]:.4g} | {values[1]:.4g} |")


def main():
    root = Path(__file__).parent / "rows/v4"
    if sys.argv[1:] == ["full"]:
        data = dict(histories(root, True))
        table([r for k in data if k.startswith("m") for r in data[k]], data["h12s11"],
              ("Four magnetic runs", "Hydrodynamic control"))
    elif not sys.argv[1:]:
        linear = [row for c, n in LINEAR for row in read(root / "linear" / f"{c}{n}.txt", c, n, 0, 0, 2)[0]]
        table(linear, [r for _, rows in histories(root) for r in rows], ("Six linear runs", "Five short runs"))
    else:
        raise SystemExit("use diagnostics.py [full]")


if __name__ == "__main__":
    main()
