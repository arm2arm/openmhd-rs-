"""Plot the measured C02 fixed-wave phase histories from the closed archive."""
import json
from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from phase_budget import read_phase_archive


def reports(root):
    archive = read_phase_archive(root)
    labels = {
        "compact-cell-averages-v1": "Compact cell averages",
        "wide-center-compact-jump-v1": "Wide center with compact jump",
    }
    for profile, title in labels.items():
        name = f"{profile}/review/outputs/review.json"
        yield title, json.loads(archive[name])["samples"]


def plot(root, output):
    with plt.rc_context({
        "font.size": 11,
        "text.color": "#17323E",
        "axes.labelcolor": "#2C4752",
        "axes.edgecolor": "#CEDADF",
        "axes.spines.right": False,
        "axes.spines.top": False,
        "xtick.color": "#496470",
        "ytick.color": "#496470",
        "figure.facecolor": "#FBFDFE",
        "axes.facecolor": "#FBFDFE",
    }):
        figure, panels = plt.subplots(2, 2, figsize=(11.4, 6.7), sharex=True, sharey="row")
        figure.subplots_adjust(left=.11, right=.97, bottom=.12, top=.79, wspace=.12, hspace=.23)
        figure.text(.11, .934, "Where the fixed-wave phase lag accumulates",
                    fontsize=22, weight="bold")
        figure.text(.11, .885, "Periodic 16³ mesh  •  Travelling Alfvén wave  •  22 accepted-time samples",
                    fontsize=11, color="#496470")
        actual_color, target_color = "#127182", "#B95D20"
        for col, (title, rows) in enumerate(reports(root)):
            time = np.array([s["time"] for s in rows])
            actual = np.array([s["phase_rate_error"] for s in rows])
            target = np.array([s["target_phase_rate_error"] for s in rows])
            phase = np.unwrap([s["magnetic_phase"] for s in rows])
            phase -= phase[0]
            target_integral = np.concatenate(([0.], np.cumsum(np.diff(time) * (target[1:] + target[:-1]) / 2)))
            fraction = time / time[-1]
            top, bottom = panels[:, col]
            top.set_title(title, fontsize=12, weight="bold", loc="left", pad=10)
            top.fill_between(fraction, actual, target, color="#CFDFE4", alpha=.55, linewidth=0)
            top.plot(fraction, actual, color=actual_color, marker="o", markersize=3, linewidth=1.8)
            top.plot(fraction, target, color=target_color, linestyle="--", linewidth=1.8)
            bottom.plot(fraction, phase, label="Realized evolution", color=actual_color,
                        marker="o", markersize=3, linewidth=1.8)
            bottom.plot(fraction, target_integral, label="Finite-volume target",
                        color=target_color, linestyle="--", linewidth=1.8)
            endpoint = f"Final {phase[-1]:+.3f} rad".replace("-", "−")
            bottom.text(.985, .955, endpoint, transform=bottom.transAxes, ha="right",
                        va="top", fontsize=10, color=actual_color, weight="bold")
            for axis in (top, bottom):
                axis.grid(axis="y", color="#E5EDF1", linewidth=.8)
                axis.axhline(0., color="#8EA6B1", linewidth=.85)
                axis.set_axisbelow(True)
                axis.set_xlim(0., 1.)
                axis.set_xticks([0., .25, .5, .75, 1.])
        panels[0, 0].set_ylabel("Phase-rate error\n(rad / time unit)")
        panels[1, 0].set_ylabel("Cumulative phase error\n(rad)")
        figure.supxlabel("Fraction of one wave period", y=.038, fontsize=11)
        figure.legend(*panels[1, 0].get_legend_handles_labels(), loc="upper right",
                      bbox_to_anchor=(.975, .895), frameon=False, fontsize=9, handlelength=2.7)
        with output.open("xb") as writer:
            figure.savefig(writer, format="png", dpi=180,
                           metadata={"Title": "Measured C02 fixed-wave phase histories"})
        plt.close(figure)


if __name__ == "__main__":
    plot(Path(sys.argv[1]), Path(sys.argv[2]))
