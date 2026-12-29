"""Plot N=32 samples from the frozen three-motion replay against the digitized paths."""

import csv
from hashlib import sha256
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, NullLocator

from full import HERE, TUBE, PINS, PANELS, paper, require

data = (HERE / "full.json").read_bytes()
raw = (TUBE / "figure-15/figure-15.csv").read_bytes()
readings = (TUBE / "figure-15/readings.csv").read_bytes()
require(sha256(data).hexdigest() == "731c4e78672cc29d0aeb8cba3da8e802285194613c3abe63c2acaf051f1db40b"
        and sha256(raw).hexdigest() == "28eb05f255719eeb5a49ff3ebf95aa345bd6f344c040c618bd48a9adab2ce17c"
        and sha256(readings).hexdigest() == PINS["figure-15/readings.csv"], "changed sources")
report = json.loads(data)
cases = report["cases"]
require(report["complete"] and report["passed"] and report["motion"] is None
        and report["figure15"] == paper(cases["fixed-32"]["history"], readings.decode()),
        "different three-motion comparison")
paths = list(csv.DictReader(raw.decode().splitlines()))

ink, muted, faint = "#172f44", "#4b6071", "#dee6eb"
blue, grey = "#3167ae", "#7d8b98"
plt.rcParams.update({"text.color": ink, "axes.labelcolor": muted, "xtick.color": muted,
                     "ytick.color": muted, "font.size": 10.5})
fig = plt.figure(figsize=(13, 7.8))
grid = fig.add_gridspec(2, 2, left=.08, right=.965, bottom=.205, top=.739,
                       wspace=.28, hspace=.36, height_ratios=(1.68, 1))
energy = fig.add_subplot(grid[0, 0])
zoom = fig.add_subplot(grid[1, 0])
axial = fig.add_subplot(grid[:, 1])

fig.text(.032, .932, "Magnetic transport over one box crossing", fontsize=20, weight="bold")
fig.text(.032, .882, "OpenMHD-RS   /   32 × 32 × 64 cells   /   fixed, jointly boosted and rigidly comoving meshes",
         fontsize=11.5, color=muted)
samples = {
    "fixed": dict(label="Fixed", marker="o", color="#ce490d", markersize=4.4, markeredgewidth=0),
    "boost": dict(label="Joint boost", marker="o", color="#422560", markersize=8.5,
                  markeredgewidth=1.35, markerfacecolor="none"),
    "comoving": dict(label="Comoving", marker="^", color="#007d69", markersize=6.4, markeredgewidth=0),
}
handles = [Line2D([], [], linestyle="none", **style) for style in samples.values()]
handles.extend([Line2D([], [], color=blue, lw=2.3, label="Figure 15   /   fixed N = 32"),
                Line2D([], [], color=grey, lw=1.5, ls="--", label="Figure 15   /   moving, N unresolved")])
fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(.021, .851), frameon=False,
           ncol=5, columnspacing=2, handletextpad=.68, fontsize=11)

for axis, title, values, limits in (
    (energy, "Figure 15   ·   magnetic energy / initial energy", [.92, .94, .96, .98, 1], (.915, 1.007)),
    (zoom, "OpenMHD-RS   ·   energy ratio near unity", [.999, .9995, 1], (.99877, 1.00016)),
    (axial, "Mean |axial field| / initial RMS field", [1e-7, 1e-6, 1e-5, 1e-4, 1e-3], (9e-8, .006)),
):
    axis.set_title(title, fontsize=12, weight="bold", color=ink, loc="left", pad=10)
    axis.set_xlim(-.025, 1.032)
    axis.set_xticks([0., .25, .5, .75, 1.], ["0", "0.25", "0.5", "0.75", "1"])
    if axis is energy:
        axis.tick_params(labelbottom=False)
    else:
        axis.set_xlabel("Time in box crossings", labelpad=8)
    if axis is axial:
        axis.set_yscale("log")
        axis.yaxis.set_minor_locator(NullLocator())
    else:
        axis.yaxis.set_major_formatter("{x:.4f}" if axis is zoom else "{x:.2f}")
    axis.set_ylim(*limits)
    axis.yaxis.set_major_locator(FixedLocator(values))
    axis.grid(color=faint, lw=.8)
    axis.set_axisbelow(True)
    axis.spines[:].set_visible(False)
    axis.tick_params(length=0, pad=6)
    panel = "Bz" if axis is axial else "B2"
    for mesh in ("fixed", "moving"):
        if (mesh == "moving" and axis is axial) or (mesh == "fixed" and axis is zoom):
            continue
        rows = [r for r in paths if r["mesh"] == mesh and r["panel"] == panel
                and r["N"] == ("32" if mesh == "fixed" else "")]
        style = dict(color=blue, lw=2.3) if mesh == "fixed" else dict(color=grey, ls="--", lw=1.5)
        axis.plot([float(r["t"]) for r in rows], [float(r["ratio"]) for r in rows], **style)
    if axis is energy:
        # Use the expanded axis below for the nearly coincident OpenMHD-RS points.
        continue
    for name, style in samples.items():
        key = PANELS[panel]
        observed = [r for r in cases[name + "-32"]["history"] if r[key] > 0]
        axis.plot([r["time"] for r in observed], [r[key] for r in observed],
                  linestyle="none", zorder=4, **style)

for axis, panel, fmt, series in [
    (energy, "B2", ".6f", [("paper", 18)]),
    (zoom, "B2", ".7f", [("comoving", -18), ("fixed", 11)]),
    (axial, "Bz", ".4g", [("paper", 8), ("fixed", -20), ("comoving", -19)]),
]:
    for name, offset in series:
        if name == "paper":
            value = report["figure15"][panel][-1]["estimate"]
            color = blue
        else:
            value = cases[name + "-32"]["history"][-1][PANELS[panel]]
            color = samples[name]["color"]
        axis.annotate(f"{value:{fmt}}", xy=(1, value), xytext=(0, offset), textcoords="offset points",
                      ha="right", fontsize=10.4, color=color, weight="bold")

fig.text(.033, .101, "Fixed and boosted samples overlap. The logarithmic axial axis omits the initial zero. "
         "Figure 15 has no moving axial curve.", color=muted, fontsize=10.2)
fig.text(.033, .054, "Published lines adapted from Springel, Mayer & Pakmor (2026), "
         "arXiv:2609.35989v1, Fig. 15 (CC BY 4.0).  Markers show saved frames.", color=muted, fontsize=9.6)
fig.savefig(HERE / "full.png", dpi=150)
