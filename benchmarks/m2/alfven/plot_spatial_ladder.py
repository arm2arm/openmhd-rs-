#!/usr/bin/env python3
"""Render the recorded C02 full-period spatial ladder and its accuracy gate."""

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter, ScalarFormatter


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("verification", type=Path)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    original = args.verification.read_bytes()
    packet = json.loads(original)
    decision = packet["decision"]
    resolution = decision["resolutions"]
    errors = decision["B_L1_over_amplitude"]
    limit = packet["finest_error_limit"]
    order = decision["finest_three_order"]
    color = "#006c68"
    verdict_color = color if decision["checks"]["finest_relative_error"] else "#bd401e"

    fig, axis = plt.subplots(figsize=(8.5, 4.65))
    fig.subplots_adjust(left=.13, right=.95, top=.79, bottom=.16)
    fig.text(.13, .92, "Full-period magnetic error", color="#182837",
             fontsize=21, weight="bold")
    fig.text(.13, .85, "Travelling oblique Alfvén wave on a fixed periodic mesh",
             color="#526579", fontsize=11)
    axis.set(xscale="log", yscale="log", xlim=(6.6, 79), ylim=(.011, .92),
             xlabel="Cells per axis", ylabel="Magnetic L1 error / wave amplitude")
    axis.set_xticks(resolution)
    axis.xaxis.set_major_formatter(ScalarFormatter())
    axis.set_yticks([.01, .02, .05, .1, .2, .5])
    axis.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    axis.minorticks_off()
    axis.spines[["top", "right"]].set_visible(False)
    axis.spines[["left", "bottom"]].set_color("#bdcbd3")
    axis.tick_params(color="#8294a0", labelcolor="#253c4a")
    axis.grid(axis="y", color="#e2e9ed", linewidth=.8)
    axis.set_axisbelow(True)
    axis.axhspan(.009, limit, color="#e9f4f0", zorder=0)
    axis.axhline(limit, color="#5e7d75", linestyle="--", linewidth=1)
    axis.plot(resolution, errors, "o-", color=color, linewidth=2.2, markersize=6)
    axis.plot(resolution[-1], errors[-1], "o", color=verdict_color, markersize=8)
    for n, error in zip(resolution[:-1], errors[:-1]):
        axis.annotate(f"{error:.2%}", (n, error), xytext=(8, 8),
                      textcoords="offset points", color=color, fontsize=10)
    axis.annotate(f"{errors[-1]:.3%}", (resolution[-1], errors[-1]),
                  xytext=(0, 12), textcoords="offset points", ha="center",
                  color=verdict_color, fontsize=11, weight="bold")
    axis.text(7.05, limit * .83, f"{limit:.0%} finest-grid limit",
              fontsize=10, color="#43625a")
    axis.text(76, .64, f"Finest-three order {order:.3f}\n"
             rf"$\Delta t \leq T/({decision['cap_per_axis']}N)$",
              ha="right", va="top", fontsize=11, color="#364d5d")
    fig.savefig(args.image, dpi=170, facecolor="white", metadata={
        "Title": "Fixed travelling Alfvén wave spatial ladder",
        "Source": hashlib.sha256(original).hexdigest(),
    })


if __name__ == "__main__":
    main()
