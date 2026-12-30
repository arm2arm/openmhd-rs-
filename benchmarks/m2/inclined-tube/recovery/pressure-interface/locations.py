"""Show both decisions on the same incoming magnetic field at tick 11."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import struct

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse

from observe import flags, interface, unpack


def sample(report, work, n):
    grid = report["grids"][str(n)]["short"]
    data = (work/f"short-interface{n}"/"coupled.bin").read_bytes()
    step, row = list(unpack(data, n, "short"))[1]
    fields = list(struct.iter_unpack("<80x3d104x", row[8:]))
    plane = [[n**3+n*((j+n//2) % n)+i for i in range(n)] for j in range(n)]
    power = [[math.hypot(*fields[i])**2 / 1e-6 for i in line] for line in plane]
    choices = {}
    for key, rule in (("pressure", flags), ("interface", interface)):
        saved = grid[key]["frames"][1]
        assert saved["step"] == step and saved["frame"] == sha256(row).hexdigest()
        marked = rule(n, fields)
        assert saved["mask"]["marks"] == sha256(marked).hexdigest()
        choices[key] = [((i+.5)/n, (j+.5)/n) for j, line in enumerate(plane)
                        for i, index in enumerate(line) if marked[index]]
    return power, choices


def plot(report, work, output):
    ink, text = "#112f45", "#495e6d"
    fig, grid = plt.subplots(2, 2, figsize=(10.2, 9.75))
    fig.subplots_adjust(left=.085, right=.865, bottom=.126, top=.857, wspace=.12, hspace=.23)
    fig.text(.067, .943, "Where the two rules select Local", color=ink, weight="bold", fontsize=18)
    fig.text(.067, .901, "Both rules start from the same inherited field at tick 11 on each grid.",
             color=text, fontsize=11)
    samples = {n: sample(report, work, n) for n in (16, 32)}
    vmax = max(v for power, _ in samples.values() for line in power for v in line)
    for row, (n, (power, choices)) in enumerate(samples.items()):
        for col, (key, dots) in enumerate(choices.items()):
            ax = grid[row, col]
            ax.set_title(f"N = {n}     {key.title()}", loc="left", fontsize=11,
                         color=ink, weight="bold", pad=8)
            im = ax.imshow(power, extent=(0, 1, 0, 1), origin="lower", interpolation="nearest",
                           cmap="viridis", vmin=0, vmax=vmax)
            t = 11/1024
            for radius in (.3-1/16, .3+1/16):
                ax.add_patch(Ellipse((.5+2*t-.25/n, .5+t), radius*math.sqrt(5), 2*radius,
                                     fill=False, ls="--", lw=1.2, edgecolor="#e8e8f4"))
            if dots:
                ax.scatter(*zip(*dots), s=(132/n)**2, color="#ff572c",
                           edgecolors="white", linewidths=.6)
            ax.tick_params(length=0, pad=5, colors=text)
            ax.spines[:].set_visible(False)
            if row:
                ax.set_xlabel("x", color=text)
            if not col:
                ax.set_ylabel("y shifted by 0.5 period", color=text)
    bar = fig.colorbar(im, cax=fig.add_axes([.88, .29, .017, .43]))
    bar.set_label("Squared field / (0.001)²", color=text)
    bar.ax.tick_params(colors=text, length=0)
    bar.outline.set_visible(False)
    fig.text(.067, .058, "Each dot marks a cell in the first plane above z = 1. Its six faces receive the Local jump.",
             color=text, fontsize=9.6)
    fig.text(.067, .030, "Dashed curves outline the old geometric rim for comparison. Neither rule uses those radii.",
             color=text, fontsize=9.6)
    fig.savefig(output, dpi=165)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("output")
    args = parser.parse_args()
    plot(json.loads(Path(__file__).with_name("report.json").read_bytes()), args.work, args.output)
