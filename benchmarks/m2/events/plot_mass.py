"""Plot measured surface mass and its orientation on the 54 retained periodic S20 cases."""

import argparse
import hashlib
import json
from fractions import Fraction
from itertools import permutations
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def midpoint(values):
    lo, hi = map(Fraction, values)
    return float((lo + hi) / 2)


def plot(mass_dir, area_dir, output):
    family = (mass_dir / "family.json").read_bytes()
    receipt = json.loads((mass_dir / "reduction.json").read_bytes())
    if (
        hashlib.sha256(family).hexdigest()
        != receipt["receipt"]["outputs"]["family.json"]["sha256"]
    ):
        raise ValueError("joint mass summary does not match its original output")
    result = json.loads(family)
    mass_bytes = (mass_dir / "index.json").read_bytes()
    area_bytes = (area_dir / "index.json").read_bytes()
    for name, data in (
        ("mass/index.json", mass_bytes),
        ("area/index.json", area_bytes),
    ):
        if hashlib.sha256(data).hexdigest() != receipt["inputs"][name]["sha256"]:
            raise ValueError("original reducer input digest " + name)
    index = json.loads(mass_bytes)
    area = json.loads(area_bytes)
    if (
        result["passed"] is not True
        or len(index["cases"]) != result["cases"]
        or result["cases"] != 54
    ):
        raise ValueError("complete periodic mass study required")
    if (
        hashlib.sha256((mass_dir / "evidence.tar.gz").read_bytes()).hexdigest()
        != index["archive_sha256"]
    ):
        raise ValueError("mass archive digest")
    if (
        hashlib.sha256((area_dir / "evidence.tar.gz").read_bytes()).hexdigest()
        != index["area_sha256"]
    ):
        raise ValueError("original geometric area archive digest")

    depths = [9, 16, 28]
    axes = list(permutations(range(3)))
    absolute = {e: [] for e in depths}
    identity = {}
    density = np.full((len(axes), len(depths)), np.nan)
    for key, row in index["cases"].items():
        original = area["cases"][key]
        if original["uuid"] != row["area_uuid"] or original["case"] != row["case"]:
            raise ValueError("mass and area must use the same original path")
        case = row["case"]
        e = case["epsilon_exponent"]
        order = tuple(case["permutation"])
        total = midpoint(row["mass"]["Jsurf"])
        absolute[e].append(total)
        if case["centre_shift_1024"] == 0:
            density[axes.index(order), depths.index(e)] = midpoint(
                row["mass"]["I_surface"]
            ) / midpoint(original["area_time"])
            if order == (0, 1, 2):
                identity[e] = total
    if not np.isfinite(density).all() or any(len(absolute[e]) != 18 for e in depths):
        raise ValueError(
            "missing combination of perturbation, centre shift or axis order"
        )

    figure, (left, right) = plt.subplots(
        1,
        2,
        figsize=(9.8, 4.2),
        layout="constrained",
        gridspec_kw={"width_ratios": [1.12, 1]},
    )
    ticks = [rf"$2^{{-{e}}}$" for e in depths]
    low = [min(absolute[e]) for e in depths]
    high = [max(absolute[e]) for e in depths]
    left.fill_between(
        depths,
        low,
        high,
        color="#afd8cd",
        alpha=0.65,
        label="Range over shifts and axis orders",
    )
    left.plot(
        depths,
        [identity[e] for e in depths],
        "o-",
        lw=2.2,
        color="#095d65",
        label="Unshifted xyz",
    )
    left.set(
        xlabel="Perturbation depth ε",
        ylabel="Absolute transported mass (code units)",
        yscale="log",
    )
    left.set_xticks(depths, ticks)
    left.grid(axis="y", alpha=0.27)
    left.spines[["top", "right"]].set_visible(False)
    left.set_title(
        "Mass through the transient face", loc="left", weight="bold", fontsize=12
    )
    left.legend(loc="lower left", frameon=False, fontsize=8.3)
    extent = np.abs(density).max()
    right.imshow(density, cmap="RdBu_r", vmin=-extent, vmax=extent, aspect="auto")
    for (i, j), value in np.ndenumerate(density):
        right.text(
            j,
            i,
            f"{value:+.3f}",
            ha="center",
            va="center",
            fontsize=9,
            color="white" if abs(value) > 0.70 * extent else "#19232c",
        )
    right.set_xticks(range(len(depths)), ticks)
    right.set_yticks(range(len(axes)), ["".join("xyz"[k] for k in q) for q in axes])
    right.set(xlabel="Perturbation depth ε", ylabel="Geometry axis order")
    right.set_title(
        "Signed mass / integrated area", loc="left", weight="bold", fontsize=12
    )
    for spine in right.spines.values():
        spine.set_visible(False)
    figure.savefig(output, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(figure)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mass", type=Path)
    parser.add_argument("area", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    plot(args.mass, args.area, args.output)
