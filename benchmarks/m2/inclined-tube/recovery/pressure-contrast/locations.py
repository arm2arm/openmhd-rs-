"""Show where the prespecified pressure criterion marked opening cells."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median
import struct

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse

from census import flags, require


def slice_at_midplane(folder, n, opening):
    data = (folder/str(n)/"coupled.bin").read_bytes()
    line = data.index(b"\n")+1
    width = 8+208*2*n**3
    frame = data[line+width:line+2*width]
    require(sha256(frame).hexdigest() == opening["frame"], "opening")
    fields = list(struct.iter_unpack("<80x3d104x", frame[8:]))
    marked = flags(n, fields)
    require(sha256(marked).hexdigest() == opening["digest"], "flags")
    # Describe the marks over the whole volume, before extracting a slice.
    values = [math.hypot(*b)**2 / 1e-6 for b, active in zip(fields, marked) if active]
    print(n, "marked cells", len(values), "minimum, median, maximum scaled pressure",
          min(values), median(values), max(values))
    # First cell plane above the midpoint. Wrap y by half a period.
    plane = [[n**3+n*((j+n//2) % n)+i for i in range(n)] for j in range(n)]
    power = [[math.hypot(*fields[k])**2 / 1e-6 for k in row] for row in plane]
    dots = [((i+.5)/n, (j+.5)/n) for j, row in enumerate(plane)
            for i, index in enumerate(row) if marked[index]]
    return power, dots, median(values)


def chart(work, report, output):
    ink, text = "#112f45", "#495e6d"
    fig, axes = plt.subplots(1, 2, figsize=(10.7, 5.85))
    fig.subplots_adjust(left=.075, right=.846, bottom=.195, top=.808, wspace=.20)
    fig.text(.055, .92, "Which cells trigger the Local jump?", color=ink,
             weight="bold", fontsize=17)
    samples = {n: slice_at_midplane(work, n, report["grids"][str(n)]["openings"][0])
               for n in (16, 32)}
    vmax = max(v for power, _, _ in samples.values() for row in power for v in row)
    for ax, (n, (power, dots, middle)) in zip(axes, samples.items()):
        ax.set_title(f"N = {n}     z = {1+.5/n:.7g}     Median = {middle:.3g}", loc="left", fontsize=10.4, color=ink, pad=9)
        im = ax.imshow(power, extent=(0, 1, 0, 1), origin="lower", interpolation="nearest",
                       cmap="viridis", vmin=0, vmax=vmax)
        t = 11/1024
        for radius in (.3-1/16, .3+1/16):
            ax.add_patch(Ellipse((.5+2*t-.25/n, .5+t), radius*math.sqrt(5), 2*radius,
                                 fill=False, ls="--", lw=1.2, edgecolor="#e8e8f4"))
        if dots:
            ax.scatter(*zip(*dots), s=(144/n)**2, color="#ff572c",
                       edgecolors="white", linewidths=.7)
        ax.set_xlabel("x", color=text)
        ax.tick_params(length=0, pad=5, colors=text)
        ax.spines[:].set_visible(False)
    axes[0].set_ylabel("y shifted by 0.5 period", color=text)
    bar = fig.colorbar(im, cax=fig.add_axes([.88, .22, .016, .57]))
    bar.set_label("Squared field / (0.001)²", color=text)
    bar.ax.tick_params(colors=text, length=0)
    bar.outline.set_visible(False)
    fig.text(.055, .075, "Dots mark cells at tick 11. Each median uses the scaled squared field of all marked cells in the full volume.",
             color=text, fontsize=10)
    fig.text(.055, .033, "Dashed curves outline the older rim for comparison. The pressure rule uses the full three-dimensional stencil.",
             color=text, fontsize=9.4)
    fig.savefig(output, dpi=160)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("output")
    args = parser.parse_args()
    chart(args.work, json.loads(Path(__file__).with_name("report.json").read_bytes()), args.output)
