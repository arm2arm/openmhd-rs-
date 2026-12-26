#!/usr/bin/env python3
"""Regenerate the extrema from the recorded measurements, including the initial states."""
from pathlib import Path
import statistics
import sys

from check import LINEAR, PILOTS, read, require, stats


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


def transport(root):
    print("| Grid | Seed | E | Maxwell | Total stress | Stress / pressure | Varying in y | "
          "Late / early E | Late / early Maxwell |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    data = dict(histories(root, True))
    for key, rows in data.items():
        if key.startswith("h"):
            continue
        n = int(key[1:3])
        first, last = stats(rows[81:161]), stats(rows[161:])
        e, maxwell, total, fraction, alpha = stats(rows[81:])
        ratios = [f"{last[i]/first[i]:.4g}" if first[i] > 0 else "—" for i in (0, 1)]
        print(f"| {2*n}² × {n} | {key[-2:]} | {e:.5g} | {maxwell:.5g} | {total:.5g} "
              f"| {alpha:.5g} | {fraction:.1%} | {ratios[0]} | {ratios[1]} |")
    print()
    print("| Run | First peak time | Peak E | Peak pressure | Early pressure | Late pressure | "
          "Largest budget residual | Largest RMS face ratio in window |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for key, rows in data.items():
        peak = max(rows[:80], key=lambda r: r["energy"])
        early, late = [statistics.fmean(r["pressure"] for r in part)
                       for part in (rows[81:161], rows[161:])]
        p = max(r["pressure"] for r in rows)
        err = max(abs(r[k]) for k in ("mass", "px", "py", "pz", "total") for r in rows)
        face = max(row["face_rms"] for row in rows[81:])
        mark = f"{peak['time']:.2f}" if key.startswith("m") else "—"
        print(f"| {key} | {mark} | {peak['energy']:.5g} | {p:.4g} | {early:.5g} | {late:.5g} | "
              f"{err:.4g} | {face:.4g} |")


def main():
    args = sys.argv[1:]
    version = args.pop(0) if args and args[0] in ("v4", "v5", "v6", "v7", "reference") else "v4"
    root = Path(__file__).parent / "rows" / version
    if args == ["transport"]:
        transport(root)
    elif args == ["full"]:
        data = dict(histories(root, True))
        table([r for k in data if k.startswith("m") for r in data[k]], data["h12s11"],
              ("Four magnetic runs", "Hydrodynamic control"))
    elif not args:
        linear = [row for c, n in LINEAR for row in read(root / "linear" / f"{c}{n}.txt", c, n, 0, 0, 2)[0]]
        table(linear, [r for _, rows in histories(root) for r in rows], ("Six linear runs", "Five short runs"))
    else:
        raise SystemExit("use diagnostics.py [v4|v5|v6|v7|reference] [full|transport]")


if __name__ == "__main__":
    main()
