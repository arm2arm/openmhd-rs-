"""Render independently measured F02 sphere error components."""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def render(index, output):
    results = json.loads(index.read_bytes())["stationary"]["results"]
    levels = (8, 16, 32)
    series = (
        ("fixed", "regular", "Fixed · regular grid"),
        ("comoving", "original", "Rigid comoving · jittered grid"),
        ("deforming", "original", "Deforming · jittered grid"),
    )
    fig, panels = plt.subplots(1, 3, figsize=(10.7, 3.65), sharey=True)
    fig.subplots_adjust(left=0.09, right=0.985, top=0.785, bottom=0.25, wspace=0.12)
    fig.suptitle("Where the compact sphere loses accuracy", x=0.09, ha="left", fontsize=17, weight="bold")
    for ax, (motion, mesh, title) in zip(panels, series):
        runs = [results[f"f02-{motion}-{mesh}-sphere-n{n}"]["decision"] for n in levels]
        ax.set_title(title, fontsize=11, loc="left")
        ax.loglog(levels, [sum(r["total_b_l1_interval"]) * 5e5 for r in runs],
                  "-o", linewidth=1.8, markersize=6, color="#264a66", label="Total")
        ax.loglog(levels, [sum(r["spatial_curl_l1_interval"]) * 5e5 for r in runs],
                  "--s", linewidth=1.55, markersize=4.8, color="#ad491d", label="Curl with exact potential")
        transport = [r["transported_a_curl_l1"] for r in runs]
        if motion == "comoving":
            if max(transport) >= 6e-20:
                raise ValueError("unexpected rigid transport scale")
            ax.text(0.06, 0.1, "Transport contribution < 6 × 10⁻²⁰\nin code units",
                    transform=ax.transAxes, fontsize=8.5, color="#30383e")
        else:
            ax.loglog(levels, [v * 1e6 for v in transport], "-.^", linewidth=1.6,
                      markersize=5, color="#14786f", label="From potential transport")
        ax.set_xticks(levels, ["8³", "16³", "32³"])
        ax.set_xticks([], minor=True)
        ax.set_ylim(3, 180)
        ax.set_xlim(7.5, 34)
        ax.grid(axis="y", which="major", color="#dce3e7")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
    panels[0].set_ylabel(r"Volume-weighted magnetic $L_1$ ($10^{-6}$)")
    fig.legend(*panels[0].get_legend_handles_labels(), loc="lower center",
               bbox_to_anchor=(0.5, 0.025), ncol=3, frameon=False, handlelength=2.6)
    fig.savefig(output, dpi=175, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("index", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    render(args.index, args.output)
