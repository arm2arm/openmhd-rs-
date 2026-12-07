#!/usr/bin/env python3
"""Plot the measured regular rigid Alfvén-wave accuracy ladders."""

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FuncFormatter, ScalarFormatter


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("verification", type=Path)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    original = args.verification.read_bytes()
    data = json.loads(original)
    waves = data["waves"]
    limit = waves["standing"]["caps"]["maximum_finest_error"]

    fig, axis = plt.subplots(figsize=(8.5, 5))
    fig.subplots_adjust(left=.14, right=.90, top=.79, bottom=.16)
    fig.text(.14, .92, "Rigid-mesh Alfvén waves", fontsize=21, weight="bold", color="#182837")
    fig.text(.14, .85, r"Full-period magnetic error on regular periodic grids  ·  $\Delta t \leq T/(16N)$",
             fontsize=10.5, color="#526579")
    axis.set(xscale="log", yscale="log", xlim=(6.8, 92), ylim=(.0045, 1),
             xlabel="Cells per axis", ylabel="Magnetic L₁ error / wave amplitude")
    axis.set_xticks([8, 16, 32, 64])
    axis.xaxis.set_major_formatter(ScalarFormatter())
    axis.yaxis.set_major_locator(FixedLocator([.005, .01, .02, .05, .1, .2, .5, 1]))
    axis.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{100 * value:g}%"))
    axis.minorticks_off()
    axis.spines[["top", "right"]].set_visible(False)
    axis.spines[["left", "bottom"]].set_color("#bdcbd3")
    axis.tick_params(color="#8294a0", labelcolor="#253c4a")
    axis.grid(axis="y", color="#e2e9ed", linewidth=.8)
    axis.set_axisbelow(True)
    axis.axhline(limit, color="#626d79", linestyle="--", linewidth=1)
    axis.text(7.5, limit * .77, rf"{limit:.0%} acceptance limit at $64^3$",
              fontsize=9, color="#526579")
    for wave, color, marker in (("standing", "#006c68", "o"), ("travelling", "#9d3e2d", "s")):
        decision = waves[wave]["decision"]
        resolution, errors = decision["resolutions"], decision["B_L1_over_amplitude"]
        order = decision["finest_three_order"]
        axis.plot(resolution, errors, marker=marker, color=color, linewidth=2, markersize=6,
                  label=f"{wave.capitalize()} · order {order:.3f}")
        axis.annotate(f"{errors[-1]:.3%}", (resolution[-1], errors[-1]), xytext=(8, 0),
                      textcoords="offset points", va="center", color=color, fontsize=11, weight="bold")
    axis.legend(loc="upper right", frameon=False, handlelength=2.3, labelcolor="#253c4a")
    fig.savefig(args.image, dpi=170, facecolor="white", metadata={
        "Title": "Regular rigid Alfvén-wave spatial ladders",
        "Source": hashlib.sha256(original).hexdigest(),
    })


if __name__ == "__main__":
    main()
