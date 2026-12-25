"""The bars of three pairs of galaxies, from benchmarks/galaxy/bar/rows."""

import csv
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
ROWS = HERE.parents[2] / "benchmarks/galaxy/bar/rows"
COLOURS = {"none": "#257de0", "hole": "#f47230"}
NAMES = {"none": "no black hole", "hole": "with a black hole"}
plt.rcParams.update({"font.size": 8, "axes.titlesize": 8, "axes.titlelocation": "left", "pdf.fonttype": 42})


def read(name, skip):
    with open(ROWS / name) as file:
        for _ in range(skip):
            next(file)
        return list(csv.DictReader(file, delimiter="\t"))


def smooth(values, half=5):
    return [mean(values[max(0, i - half):i + half + 1]) for i in range(len(values))]


figure, (strength, speed, share) = plt.subplots(1, 3, figsize=(7.1, 2.4), layout="constrained", width_ratios=[1, 1, 1.25])
for name, colour in COLOURS.items():
    for i in "123":
        rows = [row for row in read(f"{name}-{i}.tsv", 1) if float(row["gyr"]) >= 0.4]
        time = [float(row["gyr"]) for row in rows]
        label = NAMES[name] if i == "1" else None
        strength.plot(time, smooth([float(row["strength"]) for row in rows]), color=colour, lw=1, label=label)
        speed.plot(time, smooth([float(row["speed"]) for row in rows]), color=colour, lw=1)
orbits = read("orbits.tsv", 0)
kinds = ["x1", "box", "irregular", "corotation", "disk inside", "disk outside"]
for shift, (name, colour) in zip((-0.2, 0.2), COLOURS.items()):
    values = [[mean(float(r[kind]) for r in orbits if r["run"] == f"{name}-{i}" and float(r["gyr"]) > 2.05) for i in "123"] for kind in kinds]
    places = [k + shift for k in range(len(kinds))]
    share.barh(places, [mean(v) for v in values], height=0.36, color=colour)
    share.plot(sum(values, []), [p for p in places for _ in range(3)], ".", color="#222222", ms=3)
share.set(title="Share of the disc stars (%)", yticks=range(len(kinds)), yticklabels=[kind.replace("disk", "disc") for kind in kinds], xlim=(0, None))
share.invert_yaxis()
strength.set(title="Strength of the bar", xlim=(0, 3), ylim=(0, 0.65), xlabel="Gyr")
speed.set(title="Pattern speed (km/s/kpc)", xlim=(0, 3), ylim=(0, 45), xlabel="Gyr")
strength.legend(frameon=False, fontsize=7, loc="lower right")
for panel in (strength, speed, share):
    panel.spines[["top", "right"]].set_visible(False)
    panel.grid(axis="x" if panel is share else "y", color="#eeeeee")
    panel.set_axisbelow(True)
figure.savefig(HERE / "v16_bars.pdf")
