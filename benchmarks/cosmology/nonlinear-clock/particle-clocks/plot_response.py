"""Render the displacement distribution and the contribution of the largest changes."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

HERE = Path(__file__).resolve().parent
epochs = json.loads((HERE/"three.json").read_bytes())["epochs"]
ink, quiet = "#142f41", "#425d6c"
colors = {"pm": "#007378", "local": "#ab4c21"}
plt.rcParams.update({"font.size": 10, "text.color": ink, "axes.labelcolor": quiet,
                     "xtick.color": quiet, "ytick.color": ink, "axes.titleweight": "bold"})
fig, (ax, bx) = plt.subplots(1, 2, figsize=(10.7, 5.25), gridspec_kw={"width_ratios": [1.75, 1]})
fig.subplots_adjust(left=.115, right=.95, top=.70, bottom=.185, wspace=.15)
fig.text(.032, .918, "A small fraction of particles accounts for much of the displacement",
         fontsize=15, weight="bold")
fig.text(.032, .859, "262,144 matched particles   /   512³ mesh   /   each change measured from the coarse run",
         color=quiet, fontsize=10)
for axis in (ax, bx):
    axis.spines[:].set_visible(False)
    axis.tick_params(length=0, pad=6)
    axis.set_ylim(-.48, 2.48)
    axis.set_yticks([2, 1, 0])
    axis.grid(axis="x", color="#dce4e6", lw=.8)
    axis.set_axisbelow(True)
    for y in (.5, 1.5):
        axis.axhline(y, color="#e1e8e9", lw=.8)
ax.set_yticklabels([f"a = {e['scale_factor']:.3f}" for e in epochs])
bx.set_yticklabels([])
ax.set_xscale("log")
ax.set_xlim(4e-6, 4)
ax.minorticks_off()
ax.set_xticks([1e-5, 1e-4, .001, .01, .1, 1], ["0.00001", "0.0001", "0.001", "0.01", "0.1", "1"])
ax.set_title("Displacement from median to 99th percentile", loc="left", fontsize=11, pad=11)
ax.set_xlabel("Comoving Mpc/h  ·  logarithmic scale", labelpad=10)
bx.set_xlim(0, .85)
bx.set_xticks([0., .2, .4, .6, .8], ["0", "20%", "40%", "60%", "80%"])
bx.set_title("Share from the largest 1%", loc="left", fontsize=11, pad=11)
bx.set_xlabel("Fraction of squared displacement", labelpad=10)
for i, e in enumerate(epochs):
    for key, offset in (("pm", .145), ("local", -.145)):
        row = e["position"]["responses"][key]
        color, y = colors[key], 2-i+offset
        ax.plot([row["median"], row["p99"]], [y, y], color=color, lw=2)
        ax.scatter(row["median"], y, color=color, s=35, zorder=3)
        ax.scatter(row["rms"], y, color=color, s=44, marker="D", zorder=3)
        ax.scatter(row["p99"], y, facecolor="white", edgecolor=color, s=36, lw=1.6, zorder=3)
        share = row["upper_share"]
        bx.barh(y, share, color=color, height=.205)
        bx.text(share+.018, y, f"{share:.1%}", va="center", color=color, fontsize=9, weight="bold")
legend = [Line2D([], [], lw=3, color=colors[k], label=v) for k, v in
          (("pm", "Halve the PM step cap"), ("local", "Quarter local η"))]
legend += [Line2D([], [], lw=0, marker=m, markeredgecolor=ink, markerfacecolor=c, label=name)
           for m, c, name in (("o", ink, "Median"), ("D", ink, "RMS"), ("o", "white", "99th percentile"))]
fig.legend(handles=legend, loc="upper left", bbox_to_anchor=(.022, .835), frameon=False,
           ncol=5, fontsize=9.5, columnspacing=2, handletextpad=.7)
fig.text(.032, .033, "The upper 1% contains 2,622 IDs per comparison. Each epoch uses its own ranking.",
         color=quiet, fontsize=9)
fig.savefig(HERE/"displacement.png", dpi=150)
