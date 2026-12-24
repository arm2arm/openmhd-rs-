"""Charts added in version 6. Run from paper/final: python3 figures/make_v6.py [MAPS.npz]

The numbers come from the committed result pages named in each function and from
the histories in data/. Needs NumPy and Matplotlib.
"""

import csv
import json
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("pdf")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LogNorm

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, SOFT = "#191919", "#666666"
plt.rcParams.update({
    "font.size": 9, "text.color": INK, "axes.labelcolor": INK, "axes.edgecolor": "#999999",
    "xtick.color": SOFT, "ytick.color": SOFT, "axes.titlesize": 9, "axes.titlelocation": "left",
    "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
    "lines.linewidth": 1.6, "lines.markersize": 5, "axes.grid": True, "grid.color": "#e6e6e6",
    "grid.linewidth": 0.6, "axes.axisbelow": True, "pdf.fonttype": 42,
})


def save(figure, name):
    figure.savefig(HERE / name, bbox_inches="tight", pad_inches=0.03)
    plt.close(figure)


def sizes(panel, values):
    panel.set_xscale("log", base=2)
    panel.set_xticks(values, [f"${n}^3$" for n in values])
    panel.minorticks_off()


def wave_matrix():
    """benchmarks/m2/deforming-ladder/README.md, table C2 and C3."""
    page = (ROOT / "benchmarks/m2/deforming-ladder/README.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| (standing|travelling) \| (regular|displaced) \| (fixed|rigid|sampled) \| (.*)$", page, re.M)
    figure, panels = plt.subplots(1, 3, figsize=(7.1, 2.7), sharey=True)
    names = {"fixed": "Fixed cells", "rigid": "Rigidly moving cells", "sampled": "Deforming cells"}
    done = 0
    for panel, (motion, title) in zip(panels, names.items()):
        for wave, sites, kind, rest in rows:
            if kind != motion:
                continue
            values = [float(v.strip()[:-1]) for v in rest.split("|")[:4] if v.strip().endswith("%")]
            panel.plot([8, 16, 32, 64][: len(values)], values, marker="o" if sites == "regular" else "D",
                       color=BLUE if wave == "standing" else ORANGE, ls="-" if sites == "regular" else "--",
                       markerfacecolor="white" if sites == "displaced" else None, label=f"{wave}, {sites}")
            done += 1
        panel.axhline(2, color=INK, lw=0.9)
        panel.set_title(title)
        panel.set_yscale("log")
        sizes(panel, [8, 16, 32, 64])
        panel.set_xlabel("Cells")
    assert done == 12
    panels[0].text(7.6, 1.75, r"limit at $64^3$", fontsize=8, va="top")
    panels[0].set_ylabel("Magnetic error after one period\n(per cent of the wave)")
    panels[0].set_yticks([0.1, 1, 10, 100], ["0.1", "1", "10", "100"])
    figure.legend(*panels[0].get_legend_handles_labels(), loc="lower center", ncol=4, bbox_to_anchor=(0.5, -0.2))
    save(figure, "v6_wave_matrix.pdf")


def table(path, columns):
    """Rows of a Markdown table as {column: text}; the header must hold all `columns`."""
    lines = (ROOT / path).read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(lines):
        head = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and all(c in head for c in columns):
            out = []
            for row in lines[number + 2:]:
                if not row.startswith("|"):
                    return out
                out.append(dict(zip(head, (c.strip() for c in row.strip().strip("|").split("|")))))
            return out
    raise SystemExit(f"no table in {path}")


def physics():
    """Largest wave error of the M4 tests, and growth of the magnetorotational wave."""
    part = lambda text: float(text.rstrip("%"))
    fields = ["Density", "Velocity", "Pressure", "Field", "Displacement", "Particle velocity"]
    jeans = table("benchmarks/m4/jeans-wave/README.md", ["Wave", "Sites", "Energy"])
    refine = table("benchmarks/m4/jeans-refinement/README.md", ["Mesh", "Splits"])
    clocks = table("benchmarks/m4/wave-clocks/README.md", ["Restarts", "Waiting"])
    orbit = table("benchmarks/m4/orbital-wave/README.md", ["Growth rate", "Exact"])
    worst = lambda row, names: max(part(row[n]) for n in names)
    lines = [
        ("Gravity", BLUE, "o", [worst(r, fields) for r in jeans
         if (r["Wave"], r["Sites"]) == ("magnetic", "shear") and int(r["Intervals"]) == 4 * int(r["N"])]),
        ("+ split and merge", ORANGE, "s", [worst(r, fields) for r in refine
         if (r["Wave"], r["Sites"], r["Mesh"]) == ("magnetic", "through", "adaptive")
         and int(r["Intervals"]) == 4 * int(r["N"])]),
        ("+ own clocks", AQUA, "D", [worst(r, fields) for r in clocks
         if r["Sites"] == "through" and int(r["Intervals"]) == 2 * int(r["N"])
         and (r["N"], r["Processes"]) not in (("16", "1"), ("16", "4"))]),
        ("Orbital, unstable", YELLOW, "^", [worst(r, ["Radial velocity", "Azimuthal velocity", "Radial field",
         "Azimuthal field"]) for r in orbit if r["Waves"] == "1" and r["Cells"] == "through"
         and int(r["Intervals"]) == 12 * int(r["N"])]),
    ]
    figure, (left, right) = plt.subplots(1, 2, figsize=(7.1, 2.9), gridspec_kw={"wspace": 0.28})
    for name, colour, mark, values in lines:
        assert len(values) == 3, (name, values)
        print(name, values)
        wide = name == "+ split and merge"  # it lies under the next line
        left.plot([8, 16, 32], values, color=colour, marker=mark, label=name, markersize=9 if wide else 5,
                  markerfacecolor="white" if wide else colour, lw=3.5 if wide else 1.6)
    left.plot([8, 32], [60, 60 / 16], color="#999999", lw=0.9, ls=":")
    left.text(18, 14.5, "second order", color=SOFT, fontsize=8)
    left.set_yscale("log")
    left.set_yticks([0.1, 1, 10], ["0.1", "1", "10"])
    sizes(left, [8, 16, 32])
    left.set_xlabel("Cells")
    left.set_title("Largest wave error (per cent)")
    left.legend(fontsize=8, loc="lower left", handlelength=1.6)
    rows = ROOT / "benchmarks/m4/orbital-wave/rows"
    for n, colour, mark in ((8, ORANGE, "s"), (16, AQUA, "D"), (32, BLUE, "o")):
        time, size = [], []
        for line in (rows / f"orbit-1-through-{n}-{12 * n}-1-2.log").read_text().splitlines():
            word = line.split()
            if word and word[0] == "ROW":
                time.append(float(word[2]))
                size.append(np.hypot(float(word[11]), float(word[12])))
        size = np.array(size) / size[0]
        time = np.array(time)
        right.plot(time, size / np.exp(0.75 * time), color=colour, marker=mark, markevery=max(1, len(time) // 8),
                   label=f"${n}^3$")
    right.axhline(1, color=INK, lw=0.9)
    right.text(1.98, 1.0015, "theory", fontsize=8, ha="right")
    right.set_ylim(0.935, 1.006)
    right.set_xlabel(r"Time ($1/\Omega$)")
    right.set_title("Unstable orbital wave: field over theory")
    right.legend(loc="lower left")
    save(figure, "v6_physics.pdf")


def nodes():
    """benchmarks/m3/node-scaling/README.md and benchmarks/m3/own-fits/README.md."""
    matter = table("benchmarks/m3/node-scaling/README.md", ["Particles", "Later steps", "Efficiency"])
    gas = table("benchmarks/m3/node-scaling/README.md", ["Cells", "Initial solve", "One interval"])
    figure, (left, right) = plt.subplots(1, 2, figsize=(7.1, 2.8), gridspec_kw={"wspace": 0.3})
    for panel, rows, key, column, kinds in (
        (left, matter, "Particles", "Later steps", (("512³", ORANGE, "s", "$512^3$ particles"), ("256³", BLUE, "o", "$256^3$ particles"))),
        (right, gas, "Cells", "One interval", (("sampled", ORANGE, "s", "deforming cells"), ("fixed", BLUE, "o", "fixed cells"))),
    ):
        for kind, colour, mark, name in kinds:
            points = [(int(r["Nodes"]), float(r[column].split()[0])) for r in rows if r[key] == kind]
            x, y = zip(*points)
            panel.plot(x, y, color=colour, marker=mark, label=name)
            panel.plot(x, [y[0] * x[0] / v for v in x], color=colour, lw=0.9, ls=":")
        panel.set_xscale("log", base=2)
        panel.set_yscale("log")
        panel.set_xticks([1, 2, 4, 8], ["1", "2", "4", "8"])
        panel.set_xlabel("Nodes of 48 cores")
        panel.minorticks_off()
    left.set_yticks([30, 100, 300, 1000], ["30", "100", "300", "1000"])
    right.set_yticks([100, 300, 1000], ["100", "300", "1000"])
    left.set_title("Dark matter: seconds per step")
    right.set_title(r"Magnetized gas, $64^3$: seconds per interval")
    late = [r for r in table("benchmarks/m3/own-fits/README.md", ["Time, old → new"]) if r["Nodes"] in "28"]
    for kind, colour, mark in (("Deforming", ORANGE, "s"), ("Fixed", BLUE, "o")):
        points = [(int(r["Nodes"]), float(r["Time, old → new"].split("→")[1].split()[0])) for r in late if r["Cells"] == kind]
        right.plot(*zip(*points), color=colour, marker=mark, markerfacecolor="white", ls="--",
                   label="own fits only" if kind == "Fixed" else None)
    left.legend(loc="lower left")
    right.legend(loc="lower left", fontsize=8)
    save(figure, "v6_nodes.pdf")


def stars():
    """Histories in data/. merger-distance.tsv holds the distance between the centres of the two bulges."""
    def read(name, column="sfr"):
        with open(HERE.parent / "data" / f"{name}.tsv") as file:
            rows = list(csv.DictReader(file, delimiter="\t"))[0 if column == "kpc" else 1:]
        return np.array([[float(r["gyr"]), float(r[column])] for r in rows]).T
    low, high, pair, alone = map(read, ("isolated-20k", "isolated-80k", "merger-partial", "control-20k"))
    distance = read("merger-distance", "kpc")
    figure, (left, middle, right) = plt.subplots(1, 3, figsize=(7.1, 2.5), gridspec_kw={"wspace": 0.26})
    left.plot(*low, color=BLUE, label="20,000 cells")
    left.plot(*high, color=ORANGE, label="80,000 cells")
    left.set_title("One galaxy: star formation", fontsize=9)
    middle.plot(*distance, color=INK)
    middle.set_title("Encounter: distance (kpc)", fontsize=9)
    right.plot(*pair, color=ORANGE, label="two galaxies")
    right.plot(alone[0], 2 * alone[1], color=BLUE, label="twice one galaxy")
    right.set_title("Encounter: star formation", fontsize=9)
    left.set_xticks([0, 0.5, 1])
    for panel, end, top in ((left, 1.0, 8), (middle, 1.85, None), (right, 1.85, 14)):
        panel.set(xlabel="Time (Gyr)", xlim=(0, end), ylim=(0, top))
        if panel is not middle:
            panel.legend(loc="upper right", fontsize=8, handlelength=1.4)
    save(figure, "v9_star_formation.pdf")
    ratio = pair[1] / 2 / np.interp(pair[0], *alone)
    for start, end in ((0.05, 1.0), (1.5, 9)):
        part = (pair[0] >= start) & (pair[0] <= end)
        for name, at in (("largest", ratio[part].argmax()), ("smallest", ratio[part].argmin())):
            print(f"{start} to {end} Gyr, {name} rate over two alone: {ratio[part][at]:.2f} at {pair[0][part][at]:.2f} Gyr, "
                  f"{pair[1][part][at]:.2f} per year")


def linear(a):
    """Linear growth factor for the matter density 0.308 of the box, up to a constant."""
    x = ((np.arange(20000) + 0.5) / 20000 * a**2.5) ** 0.4
    rate = lambda s: np.sqrt(0.308 / s**3 + 0.692)
    return rate(a) * np.sum(1 / (x * rate(x)) ** 3 / (2.5 * x**1.5)) * a**2.5 / 20000


def matter():
    """data/dark-matter-128.json."""
    data = json.loads((HERE.parent / "data/dark-matter-128.json").read_text())
    start = data["new_solver"][0]
    k = 2 * np.pi / 50 * np.arange(1, 33)
    figure, (left, right) = plt.subplots(1, 2, figsize=(7.1, 2.9), gridspec_kw={"wspace": 0.28})
    for row, colour, mark in zip(data["new_solver"][1:], (YELLOW, AQUA, ORANGE, BLUE), "^Dso"):
        left.plot(k, row["power"], color=colour, marker=mark, ms=3, lw=1.2, label=f"z = {1 / row['a'] - 1:.0f}")
        left.plot(k, np.array(start["power"]) * (linear(row["a"]) / linear(start["a"])) ** 2, color=colour, lw=0.9, ls=":")
    left.set(xscale="log", yscale="log", xlabel=r"Wavenumber ($h$ Mpc$^{-1}$)")
    left.set_xticks([0.2, 0.5, 1, 2, 4], ["0.2", "0.5", "1", "2", "4"])
    left.minorticks_off()
    left.set_title(r"Power spectrum ($h^{-3}$ Mpc$^3$)")
    left.legend(loc="lower left", fontsize=8, handlelength=1.4)
    a, size = np.array(data["growth"]).T
    theory = np.array([(linear(v) / linear(start["a"])) ** 2 for v in a])
    right.axvspan(8, 64, color="#f2f2f2", lw=0, zorder=0)
    right.axhline(0, color=INK, lw=0.9)
    right.plot(1 / a, 100 * (size / size[0] / theory - 1), color=BLUE)
    right.set(xscale="log", xlabel="1 + z", xlim=(64, 2))
    right.set_xticks([64, 32, 16, 8, 4, 2], ["64", "32", "16", "8", "4", "2"])
    right.minorticks_off()
    right.text(60, -11, "tested here\n(limit 3%)", fontsize=8, color=SOFT)
    right.set_title("Largest waves: per cent from linear growth")
    save(figure, "v6_dark_matter_power.pdf")
    print("growth", {round(1 / v - 1, 1): round(100 * (s / size[0] / g - 1), 2) for v, s, g in zip(a[::5], size[::5], theory[::5])})
    new, old = data["new_solver"][-1]["power"], data["older_solver"][0]["power"]
    print("two solvers at z = 1:", max(abs(p / q - 1) for p, q in zip(new, old)))


def maps(path):
    """A slab of the box. The maps come from snapshots that are not in the repository."""
    data = np.load(path)
    figure, panels = plt.subplots(1, 4, figsize=(7.1, 1.85), dpi=300, gridspec_kw={"wspace": 0.03})
    for panel, name in zip(panels, sorted(data.files)):
        panel.imshow(np.clip(data[name], 0.05, None), norm=LogNorm(0.1, 100), cmap="magma", origin="lower",
                     extent=[0, 50, 0, 50], interpolation="bilinear")
        panel.set(xticks=[], yticks=[])
        panel.grid(False)
        for side in panel.spines.values():
            side.set_visible(False)
        panel.text(2, 48, f"z = {1 / float(name[1:]) - 1:.0f}", color="white", va="top", fontsize=9)
    panels[0].plot([2, 12], [3, 3], color="white", lw=1.5)
    panels[0].text(2, 4, "10 Mpc/h", color="white", ha="left", va="bottom", fontsize=7)
    figure.savefig(HERE / "v6_dark_matter.png", bbox_inches="tight", pad_inches=0.02)


if __name__ == "__main__":
    wave_matrix()
    physics()
    nodes()
    stars()
    matter()
    if len(sys.argv) > 1:
        maps(sys.argv[1])
