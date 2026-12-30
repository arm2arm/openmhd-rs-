"""Display the inherited masks or two openings of the continuous Interface run."""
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


def samples(report, work, n, history):
    mode, file = ("track", "history.bin") if history else ("short", "coupled.bin")
    cases = report["grids"][str(n)][mode]
    data = (work/f"{mode}-interface{n}"/file).read_bytes()
    plane = [[n**3+n*((j+n//2) % n)+i for i in range(n)] for j in range(n)]
    panels = []
    for pos, (step, row) in enumerate(unpack(data, n, mode)):
        tick = step//(n//16)
        if history:
            if tick not in (0, 48):
                continue
            views = [("interface", interface, f"Interface at tick {tick}")]
        else:
            if step != 11*(n//16):
                continue
            views = [("pressure", flags, "Pressure"), ("interface", interface, "Interface")]
        fields = list(struct.iter_unpack("<80x3d104x", row[8:]))
        power = [[math.hypot(*fields[i])**2 / 1e-6 for i in line] for line in plane]
        for key, rule, label in views:
            saved = cases[key]["frames"][pos]
            assert saved["step"] == step and saved["frame"] == sha256(row).hexdigest()
            marked = rule(n, fields)
            assert saved["mask"]["marks"] == sha256(marked).hexdigest()
            dots = [((i+.5)/n, (j+.5)/n) for j, line in enumerate(plane)
                    for i, index in enumerate(line) if marked[index]]
            panels.append((power, dots, tick, label))
    assert len(panels) == 2
    return panels


def plot(report, work, output, history=False):
    ink, text = "#112f45", "#495e6d"
    fig, grid = plt.subplots(2, 2, figsize=(10.2, 9.75))
    fig.subplots_adjust(left=.085, right=.865, bottom=.126, top=.857, wspace=.12, hspace=.23)
    if history:
        title = "The two-sided rule also selects weak fields"
        caption = "The Interface run starts from the original seed. Tick 48 is 3/64 of a crossing."
    else:
        title = "Where the two rules select Local"
        caption = "Both rules start from the same inherited field at tick 11 on each grid."
    fig.text(.067, .943, title, color=ink, weight="bold", fontsize=18)
    fig.text(.067, .901, caption, color=text, fontsize=11)
    rows = {n: samples(report, work, n, history) for n in (16, 32)}
    vmax = max(v for panels in rows.values() for p, *_ in panels for line in p for v in line)
    for row, (n, panels) in enumerate(rows.items()):
        for col, (power, dots, tick, label) in enumerate(panels):
            ax = grid[row, col]
            ax.set_title(f"N = {n}     {label}", loc="left", fontsize=11,
                         color=ink, weight="bold", pad=8)
            im = ax.imshow(power, extent=(0, 1, 0, 1), origin="lower", interpolation="nearest",
                           cmap="viridis", vmin=0, vmax=vmax)
            t = tick/1024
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
    fig.text(.067, .030, "Dashed curves outline the old geometric rim for comparison. Selection uses no such radii.",
             color=text, fontsize=9.6)
    fig.savefig(output, dpi=165)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("output")
    parser.add_argument("--history", action="store_true")
    args = parser.parse_args()
    plot(json.loads(Path(__file__).with_name("report.json").read_bytes()),
         args.work, args.output, args.history)
