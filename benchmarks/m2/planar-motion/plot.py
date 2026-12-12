"""Static figure and optional movie of actual plane samples from the REANA runs."""
import argparse
import hashlib
import json
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.animation import FFMpegWriter
from matplotlib.lines import Line2D
import numpy as np

from compare import EDGES, END, load, measure, require, sod, wave

INK, MUTED, GRID = "#112D43", "#496075", "#DAE3E9"
DATA, GHOST, MARK = "#007E8D", "#8392A2", "#A84111"
CASES = ("wave", "sod")
WINDOWS = ((0., 1.), (0.56, 0.96))
LIMITS = ((0.877, 1.125), (0., 1.14))


def checked(folder, n):
    report = json.loads((folder / "report.json").read_bytes())
    series = {}
    for case in CASES:
        key = f"p-{case}-centroid-{n}"
        info = report["cases"][key]
        path = folder / (key + ".gz")
        require(info["run"]["case"]["source"] == report["builds"]["plane-build"]["source"]
                and info["run"]["case"]["motion"] == "centroid"
                and info["run"]["case"]["n"] == n
                and info["run"]["case"]["problem"] == case
                and info["run"]["compressed"] == hashlib.sha256(path.read_bytes()).hexdigest(),
                "unexpected endpoint identity")
        result = measure(path, case, n)
        require(all(np.allclose(value, info["metrics"][name], atol=1e-13, rtol=1e-12)
                    for name, value in result.items()), "inconsistent measurements")
        series[case] = load(path, case, n)[0], result
    return series


def plot_case(fig, index, case, data, frame):
    samples, stats = data
    n = samples.shape[1]
    row = samples[frame]
    time = row[0, 1]
    origin = (0.08, 0.564)[index]
    upper = fig.add_axes((origin, .52, .393, .30))
    lower = fig.add_axes((origin, .15, .393, .244))
    title = ("Right-moving sound wave", "Sod shock tube  ·  detail")[index]
    text_time = f"{time:.5f}" if frame != 32 else str(time)
    fig.text(origin, .847, title, size=14, weight="bold")
    fig.text(origin+.393, .847, "t = " + text_time, size=11, ha="right", color=MUTED)
    for ax in (upper, lower):
        ax.set_xlim(*WINDOWS[index])
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(length=0, pad=5, labelsize=10)
        ax.set_xticks(np.arange(0., 1.01, .2) if index == 0 else np.arange(.6, .951, .05))
    upper.set_ylim(*LIMITS[index])
    upper.grid(axis="y", color=GRID, lw=.7)
    upper.set_ylabel("Gas density  ρ")
    upper.set_yticks([.90, .95, 1, 1.05, 1.10] if not index else np.arange(.2, 1.1, .2))
    x = np.linspace(*WINDOWS[index], 3601)
    reference = (wave, sod)[index]
    upper.plot(x, reference(x, 0.), color=GHOST, lw=1.6, dashes=(4, 3))
    upper.plot(x, reference(x, time), color=INK, lw=1.7)
    upper.plot(row[:, 4], row[:, 6], "o", ms=5, mec=DATA, mew=1.2, mfc="white")
    upper.set_axisbelow(True)
    if case == "sod" and frame >= 22:
        contact, shock = 0.75 + time * EDGES[-2:]
        for label, x0, y0, x1, y1 in [("contact", contact, .35, contact-.035, .66),
                                       ("shock", shock, .2, shock+.036, .49)]:
            upper.annotate(label, (x0, y0), xytext=(x1, y1), ha="center",
                           fontsize=10, color=MARK,
                           arrowprops=dict(arrowstyle="-", linewidth=1., color=MARK))
    if case == "wave" and frame == 32:
        upper.annotate("peak", (.39, 1.104), xytext=(.54, 1.095), fontsize=10, color=MARK,
                       arrowprops=dict(arrowstyle="-", linewidth=1., color=MARK))
    # Boundaries between saved times display the mean of the two measured faces.
    # The overplotted tracks join the 33 actual generator positions.
    pos, center, width, rho = samples[:, :, 3:7].transpose(2, 0, 1)
    walls = np.column_stack((center[:, 0] - width[:, 0] / 2, center + width / 2))
    times = samples[:, 0, 1]
    half_t = np.r_[0., (times[1:] + times[:-1]) / 2, END[case]]
    half_x = np.vstack((walls[0], (walls[1:] + walls[:-1]) / 2, walls[-1]))
    max_t = frame + 1
    cmap = mpl.colors.LinearSegmentedColormap.from_list("density", ["#FCF2D8","#8CD2C9","#08748B"])
    lower.pcolormesh(half_x[:max_t+1], half_t[:max_t+1, None] * np.ones(n+1), rho[:max_t],
                     shading="flat", cmap=cmap, vmin=LIMITS[index][0], vmax=LIMITS[index][1])
    lower.plot(pos[:max_t], times[:max_t], lw=.63, color=INK, alpha=.66)
    speeds = (1.12,) if index == 0 else EDGES[-2:]
    for speed in speeds:
        start = .25 if index == 0 else .75
        lower.plot(start+speed*times[:max_t], times[:max_t], color=MARK, lw=2., dashes=(3, 2))
    lower.set_ylim(0, END[case])
    lower.set_yticks([0., .04, .08, .12] if not index else [0., .02, .04, .06])
    lower.set_xlabel("Position  x")
    lower.set_ylabel("Time")
    fig.text(origin, .426, ("Wave crest", "Contact and shock")[index],
             size=12, weight="bold")
    if frame == 32:
        fig.text(origin+.393, .426, f"Relative density L1   {stats['relative_l1']:.2%}",
                 ha="right", fontsize=10, color=MUTED)


def draw(fig, series, n, frame):
    fig.clear()
    fig.text(.052, .943, f"Centroid-regularized moving mesh    /    {n} × 4 × 4", size=19, weight="bold")
    fig.legend(handles=[
        Line2D([], [], lw=1.6, color=GHOST, ls="--", label="Initial density"),
        Line2D([], [], lw=1.7, color=INK, label="Exact solution"),
        Line2D([], [], color=DATA, ls="", marker="o", ms=5, mew=1.25, mfc="white",
               label="Moving cell averages")],
        frameon=False, loc="upper right", bbox_to_anchor=(.963, .93), ncol=3, fontsize=11)
    for k, case in enumerate(CASES):
        plot_case(fig, k, case, series[case], frame)
    fig.text(.052, .025, "Thin lines track generators. Orange dashes follow the exact features. "
             "Darker shading indicates denser gas within each panel.", color=MUTED, size=10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("n", type=int)
    parser.add_argument("output", type=Path)
    parser.add_argument("--movie", type=Path)
    parser.add_argument("--dpi", type=int, default=160)
    args = parser.parse_args()
    series = checked(args.archive, args.n)
    mpl.rcParams.update({"font.family":"DejaVu Sans", "text.color":INK, "axes.labelcolor":MUTED,
                         "axes.edgecolor":GRID, "xtick.color":MUTED, "ytick.color":MUTED})
    fig = plt.figure(figsize=(12, 8), facecolor="white")
    draw(fig, series, args.n, 32)
    fig.savefig(args.output, dpi=args.dpi)
    if args.movie:
        writer = FFMpegWriter(fps=4, codec="libx264", extra_args=["-crf", "16", "-pix_fmt", "yuv420p",
                                                                 "-movflags", "+faststart"])
        with writer.saving(fig, str(args.movie), dpi=120):
            for i in range(33):
                draw(fig, series, args.n, i)
                writer.grab_frame()
            for _ in range(6):
                writer.grab_frame()
    plt.close(fig)


if __name__ == "__main__":
    main()
