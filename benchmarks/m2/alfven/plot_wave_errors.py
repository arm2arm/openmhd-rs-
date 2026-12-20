"""Plot measured magnetic errors and raw divergence in the archived B01 histories."""
import argparse
import gzip
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator

from wave_errors import DEFAULT, ERROR, OPERATORS, review, require
from check_b01_extension import SERIES
from check_b01_gauge import PERIOD


INK = "#172d43"
MUTED = "#49647a"
COLORS = ("#006e7d", "#b7471b")
WAVES = ("standing", "travelling")


def render(folder, output):
    record = json.loads((folder/"verification.json").read_bytes())
    through = record["through"]
    require(type(through) is int and through in SERIES and 52 <= through <= 128,
            "unregistered wave window")
    require(record == review(folder, through), "unverified wave history")
    data = {}
    for wave in WAVES:
        readings = []
        for i in range(3):
            rows = json.loads(gzip.decompress((folder/f"{wave}-{i}.json.gz").read_bytes()))
            readings.append([rows[0]["before"], *(r["after"] for r in rows)])
        data[wave] = readings
    x = [100.*s["time"]/PERIOD for s in data["standing"][0]]
    require(all([100.*s["time"]/PERIOD for s in run] == x for group in data.values() for run in group),
            "unaligned frame times")

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "text.color": INK,
                         "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED})
    fig = plt.figure(figsize=(12, 6.7), facecolor="#f9fafb")
    fig.text(.067, .928, "Moving Alfvén waves  /  8³ cells", fontsize=20, weight="bold")
    fig.text(.067, .876, f"{through} of 128 windows    •    {record['reviews']} physical reviews    •    "
             f"{record['intervals']:,} accepted intervals across six runs",
             fontsize=11, color=MUTED)
    a, b = [fig.add_axes([l, .29, .392, .432]) for l in (.073, .566)]
    for ax, title, caption in ((a, "Magnetic field error", "Volume-weighted L1 as % of wave amplitude"),
                               (b, "Raw divergence", "Volume-weighted RMS × 1,000 in field per box length")):
        ax.set_facecolor("#f9fafb")
        ax.text(0., 1.19, title, transform=ax.transAxes, fontsize=14, weight="bold")
        ax.text(0., 1.08, caption, transform=ax.transAxes, color=MUTED)
        ax.tick_params(length=0, pad=6)
        ax.set_xlim(-.3, x[-1] + .675)
        ax.xaxis.set_major_locator(FixedLocator(range(0, int(x[-1])+1, 10)))
        ax.grid(axis="y", color="#d4e0e5", linewidth=.85)
        ax.spines[:].set_visible(False)
        ax.set_xlabel("Elapsed period (%)", labelpad=9)
    a.set_ylim(68.40 if through == 52 else 68.30, 69.33)
    a.set_yticks([68.5, 68.7, 68.9, 69.1, 69.3])
    b.set_ylim(.0, 2.0)
    b.set_yticks([0., .5, 1., 1.5, 2.])
    styles = ("-", (0, (1., 2.)), (0, (5., 2.)))
    upper = max(WAVES, key=lambda w: max(frame[-1][ERROR] for frame in data[w]))
    for color, wave in zip(COLORS, WAVES):
        group = data[wave]
        values = [100.*max(frame[i][ERROR] for frame in group) for i in range(len(x))]
        require(all(a.get_ylim()[0] <= v <= a.get_ylim()[1] for v in values),
                "field error outside plotted range")
        a.plot(x, values, color=color, lw=2.4, label=wave.capitalize())
        a.plot(x[-1], values[-1], "o", ms=5, color=color)
        shift = 15 if through >= 84 else (11 if wave == "standing" else 24)
        if through > 88 and wave == "travelling":
            # Keep the text below the entire rising limb where the two
            # endpoints approach one another near three quarters of a period.
            shift = -60 if values[-1] > 68.64 else 12
        # The W96 endpoints are close enough for their labels to fit in
        # the gutter. Keep the older plot placements reproducible.
        if through >= 96:
            offset = (7, 3 if wave == upper else -8)
            align = "left"
        else:
            offset, align = (-3, shift), "right"
        a.annotate(f"{values[-1]:.2f}%", (x[-1], values[-1]), xytext=offset,
                   textcoords="offset points", color=color, ha=align, weight="bold")
        for op, style, text in zip(OPERATORS, styles, ("Cell LS", "Face mean", "Limited face")):
            peaks = [1000.*max(frame[i]["divergence_rms"][op] for frame in group) for i in range(len(x))]
            require(all(0. <= v <= b.get_ylim()[1] for v in peaks),
                    "divergence outside plotted range")
            b.plot(x, peaks, color=color, ls=style, lw=2.6 if op == "face_mean" else 1.6,
                   label=text if wave == "standing" else None)
    a.legend(loc="upper center", bbox_to_anchor=(.5, -.242), ncol=2, frameon=False, handlelength=2.2)
    legend = b.legend(loc="upper center", bbox_to_anchor=(.5, -.242), ncol=3, frameon=False,
                      handlelength=2.2, columnspacing=1.1)
    for line in legend.get_lines():
        line.set_color(MUTED)
    fig.text(.067, .062, "Each point shows the worst of three frames. The field error starts at 69.26% of the perturbation amplitude.",
             color=MUTED)
    fig.text(.067, .026, "The left scale is expanded. Cell least-squares and arithmetic-face divergences nearly coincide.", color=MUTED)
    fig.savefig(output, dpi=160, facecolor=fig.get_facecolor(), metadata={"Software": "OpenMHD-RS"})
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--folder", type=Path, default=DEFAULT)
    args = cli.parse_args()
    render(args.folder, args.output)
