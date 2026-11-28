"""Plot measured fixed-mesh time errors, reference floors, and the finite-endpoint control."""

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def load_verified(directory, field, planes):
    path = directory / f"{field}-{planes}.json"
    data = path.read_bytes()
    proof = json.loads((directory / f"{field}-{planes}-reduction.json").read_bytes())
    if (
        hashlib.sha256(data).hexdigest()
        != proof["receipt"]["outputs"]["summary.json"]["sha256"]
    ):
        raise ValueError(
            f"reduction summary does not match its original receipt: {path}"
        )
    return json.loads(data)


def plot(original, control, planes, output):
    fig, axes = plt.subplots(2, 2, figsize=(9, 6.2), sharex=True, layout="constrained")
    for col, (field, title) in enumerate(
        (("advection", "Translating helix"), ("stationary", "Stationary helix"))
    ):
        actual = load_verified(original, field, planes)
        historical = load_verified(control, field, planes)
        if (
            actual["source"] != historical["main_source"]
            or not actual["planes"] == historical["planes"] == planes
        ):
            raise ValueError("mixed reference generations or resolutions")
        for row, stage in enumerate(("predictor", "final")):
            ax = axes[row, col]
            a = actual["stages"][stage]
            h = historical["stages"][stage]
            steps = [r["steps"] for r in a["rows"]]
            if steps != [r["steps"] for r in h["rows"]]:
                raise ValueError("inconsistent step ladder")
            main = np.array([r["error"]["field"] for r in a["rows"]])
            previous = np.array([r["legacy_error"]["field"] for r in h["rows"]])
            floor = np.array(a["gates"]["field"]["floors"])
            ax.plot(
                steps,
                main,
                "o-",
                lw=2.1,
                color="#126a73",
                ms=5,
                label="Covariant Heun",
                zorder=4,
            )
            ax.plot(
                steps,
                previous,
                "s--",
                lw=1.8,
                color="#ba572a",
                ms=4.6,
                markerfacecolor="white",
                label="Finite-endpoint control",
                zorder=3,
            )
            ax.plot(
                steps,
                floor,
                ":",
                lw=1.7,
                color="#736089",
                label="RK4 reference floor",
                zorder=2,
            )
            guide = 1.5 * max(main[0], previous[0]) * (steps[0] / np.array(steps)) ** 2
            ax.plot(
                steps, guide, "-.", color="#75838c", lw=1.0, label="Second-order slope"
            )
            ax.set_xscale("log", base=2)
            ax.set_yscale("log", base=10)
            ax.set_xticks(steps, steps)
            ax.grid(which="major", color="#d8e1e4", linewidth=0.7)
            for side in ("top", "right"):
                ax.spines[side].set_visible(False)
            if row == 0:
                ax.set_title(title, loc="left", fontweight="bold", fontsize=13)
            if row == 1:
                ax.set_xlabel("Timesteps to T = 1/32")
            if col == 0:
                ax.set_ylabel(
                    ("First predictor" if row == 0 else "Final state")
                    + "\nRelative magnetic RMS error"
                )
            ax.text(
                0.04,
                0.07,
                f"Measured Heun order  {a['gates']['field']['order']:.2f}",
                transform=ax.transAxes,
                fontsize=9,
                color="#105c63",
                bbox={
                    "facecolor": "white",
                    "alpha": 0.9,
                    "edgecolor": "none",
                    "pad": 2,
                },
            )
    fig.suptitle(
        f"Magnetic time accuracy on {planes}³ deforming Voronoi cells",
        fontweight="bold",
        fontsize=16,
    )
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(
        handles, labels, loc="outside lower center", ncol=4, frameon=False, fontsize=9
    )
    fig.savefig(output, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference", type=Path)
    p.add_argument("control", type=Path)
    p.add_argument("planes", type=int, choices=(4, 6))
    p.add_argument("output", type=Path)
    a = p.parse_args()
    plot(a.reference, a.control, a.planes, a.output)
