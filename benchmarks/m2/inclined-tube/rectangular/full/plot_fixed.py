"""Overlay the recorded fixed N=32 frames on the visible v1 Figure 15 paths."""
import csv
from hashlib import sha256
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

from full import HERE, TUBE, PINS, PANELS, paper, require

data = (HERE/"fixed.json").read_bytes()
raw = (TUBE/"figure-15/figure-15.csv").read_bytes()
readings = (TUBE/"figure-15/readings.csv").read_bytes()
require(sha256(data).hexdigest() == "cab592e8eafe67e57086dc3b58ea6b50c4f84c32ed59df6d6fc7b28f50c9320c"
        and sha256(raw).hexdigest() == "28eb05f255719eeb5a49ff3ebf95aa345bd6f344c040c618bd48a9adab2ce17c"
        and sha256(readings).hexdigest() == PINS["figure-15/readings.csv"], "changed sources")
report = json.loads(data)
history = report["cases"]["fixed-32"]["history"]
require(report["motion"] == "fixed" and report["case_passed"] and report["passed"] is None
        and report["figure15"] == paper(history, readings.decode()), "different comparison")
paths = [r for r in csv.DictReader(raw.decode().splitlines()) if r["N"] == "32" and r["mesh"] == "fixed"]
ink, quiet, source, measured = "#172f44", "#4b6071", "#2463a3", "#ad440c"
plt.rcParams.update({"text.color": ink, "axes.labelcolor": quiet, "xtick.color": quiet,
                     "ytick.color": quiet, "font.size": 10})
fig, axes = plt.subplots(1, 2, figsize=(11.6, 5.85))
fig.subplots_adjust(left=.085, right=.965, bottom=.26, top=.70, wspace=.32)
fig.text(.035, .917, "Inclined flux tube over one crossing", fontsize=18, weight="bold")
fig.text(.035, .853, "Fixed grid   /   32 × 32 × 64 cells   /   each series normalized to its own initial field",
         color=quiet, fontsize=11)
fig.legend(handles=[Line2D([], [], lw=2.2, color=source, label="Springel, Mayer & Pakmor (2026), Fig. 15"),
                    Line2D([], [], color=measured, marker="o", lw=0, label="OpenMHD-RS saved frames")],
           loc="upper left", bbox_to_anchor=(.026, .83), frameon=False, ncol=2, handlelength=2.7)
for ax, (panel, key) in zip(axes, PANELS.items()):
    energy = panel == "B2"
    rows = [r for r in paths if r["panel"] == panel]
    require(len(rows) == (65 if energy else 64), "incomplete path")
    ax.set_title("Magnetic energy / initial energy" if energy else "Mean |axial field| / initial RMS field",
                 fontsize=11, loc="left", weight="bold", color=ink, pad=12)
    ax.set_xlim(-.02, 1.035)
    ax.set_xticks([0., .25, .5, .75, 1.], ["0", "0.25", "0.5", "0.75", "1"])
    ax.set_xlabel("Time in box crossings", labelpad=8)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=6)
    ax.set_axisbelow(True)
    ax.grid(color="#e0e6ea", lw=.85)
    if energy:
        ax.set_ylim(.91, 1.009)
        ax.set_yticks([.92, .94, .96, .98, 1.])
    else:
        ax.set_yscale("log")
        ax.set_ylim(.000185, .00325)
        ax.yaxis.set_major_locator(FixedLocator([.0002, .0005, .001, .002, .003]))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:g}"))
        ax.yaxis.set_minor_locator(NullLocator())
    ax.plot([float(r["t"]) for r in rows], [float(r["ratio"]) for r in rows], color=source, lw=2.3)
    samples = [v for v in history if energy or v[key] > 0]
    ax.scatter([v["time"] for v in samples], [v[key] for v in samples],
               color=measured, s=48, zorder=4, edgecolor="white", lw=.9)
    for value, color, offset in ((samples[-1][key], measured, -17),
                                 (report["figure15"][panel][-1]["estimate"], source, 20 if energy else 9)):
        ax.annotate(f"{value:.5f}" if energy else f"{value:.6f}", xy=(1, value),
                    xytext=(-5, offset), textcoords="offset points", ha="right",
                    color=color, fontsize=10, weight="bold")
fig.text(.035, .111, "The axial scale is logarithmic. The initial zero is omitted. Lines trace the published drawing.",
         color=quiet, fontsize=9.5)
fig.text(.035, .056, "Adapted from arXiv:2609.35989v1, Fig. 15 (CC BY 4.0).  OpenMHD-RS run om26-fct27f-fixed-32.1.",
         color=quiet, fontsize=9)
fig.savefig(HERE/"fixed.png", dpi=150)
