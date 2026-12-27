"""Shares of four orbit types over time, from benchmarks/galaxy/bar/rows/orbits.tsv. Needs Matplotlib."""

import csv
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
COLOURS = {"none": ("#257de0", "no black hole"), "hole": ("#f47230", "with a black hole")}
INK, SOFT = "#191919", "#666666"
plt.rcParams.update({"font.size": 8, "axes.titlesize": 8, "axes.titlelocation": "left", "pdf.fonttype": 42,
                     "text.color": INK, "xtick.color": SOFT, "ytick.color": SOFT, "axes.edgecolor": "#999999"})
with open(HERE.parents[2] / "benchmarks/galaxy/bar/rows/orbits.tsv") as file:
    rows = [row for row in csv.DictReader(file, delimiter="\t") if float(row["gyr"]) > 0.45]

panels = {"x1": "Along the bar (x$_1$)", "box": "Box", "irregular": "Irregular (lower limit)", "disk inside": "Disc inside corotation"}
figure, axes = plt.subplots(1, 4, figsize=(7.1, 2.2), layout="constrained")
for panel, (kind, title) in zip(axes, panels.items()):
    panel.axvspan(2.05, 3.05, color="#f1f1f1", lw=0)
    for name, (colour, label) in COLOURS.items():
        runs = [[(float(r["gyr"]), float(r[kind])) for r in rows if r["run"] == f"{name}-{i}"] for i in "123"]
        assert len({tuple(t for t, _ in run) for run in runs}) == 1
        for run in runs:
            panel.plot(*zip(*run), color=colour, lw=0.6, alpha=0.45)
        panel.plot([t for t, _ in runs[0]], [mean(p[1] for p in points) for points in zip(*runs)], color=colour, lw=1.8, label=label)
    panel.set(title=title, xlim=(0.5, 3.05), ylim=(0, None), xlabel="Gyr")
    panel.spines[["top", "right"]].set_visible(False)
    panel.grid(axis="y", color="#e6e6e6", lw=0.6)
    panel.set_axisbelow(True)
axes[0].set_ylabel("Share of the disc stars (%)")
figure.legend(*axes[0].get_legend_handles_labels(), loc="outside lower center", ncols=2, frameon=False)
figure.savefig(HERE / "v25_orbits.pdf")
