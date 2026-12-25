"""The merger of two galaxies at two resolutions, from benchmarks/galaxy/merger-3d/rows."""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
ROWS = HERE.parents[2] / "benchmarks/galaxy/merger-3d/rows"
plt.rcParams.update({"font.size": 8, "axes.titlesize": 8, "axes.titlelocation": "left", "pdf.fonttype": 42})


def read(name):
    with open(ROWS / name) as file:
        rows = list(csv.DictReader(file, delimiter="\t"))
    return {key: [float(row[key]) for row in rows] for key in rows[0]}


figure, (orbit, rate, burst) = plt.subplots(1, 3, figsize=(7.1, 2.3), layout="constrained")
for run, colour, label in (("merger-1", "#f47230", "standard"), ("merger-2", "#257de0", "finer")):
    centres, history = read(run + "-centres.tsv"), read(run + ".tsv")
    orbit.plot(centres["gyr"], centres["kpc"], color=colour, lw=1.2, label=label)
    for panel in (rate, burst):
        panel.plot(history["gyr"], history["sfr"], color=colour, lw=1.2, label=label)
alone = read("control-1.tsv")
for panel in (rate, burst):
    panel.plot(alone["gyr"], [2 * value for value in alone["sfr"]], color="#777777", lw=1.0, ls="--", label="two alone")
orbit.set(title="Distance between the centres (kpc)", xlim=(0, 2.5), ylim=(0, 125))
rate.set(title=r"Star formation ($M_\odot$ per year)", xlim=(0, 2.5), ylim=(0, 18))
burst.set(title="The burst", xlim=(1.7, 2.2), ylim=(0, 18))
burst.legend(frameon=False, fontsize=7, loc="upper right", borderaxespad=0)
for panel in (orbit, rate, burst):
    panel.set_xlabel("Gyr")
    panel.spines[["top", "right"]].set_visible(False)
    panel.grid(axis="y", color="#eeeeee")
    panel.set_axisbelow(True)
figure.savefig(HERE / "v15_finer_merger.pdf")
