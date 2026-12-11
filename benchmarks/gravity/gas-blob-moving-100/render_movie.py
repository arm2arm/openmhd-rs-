#!/usr/bin/env python3
"""Render an MP4 comparison from the accepted REANA Voronoi snapshots."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PatchCollection
from matplotlib.colors import LogNorm
from matplotlib.patches import Circle, Rectangle
from matplotlib.ticker import FormatStrFormatter, LogFormatterMathtext

from check import PARAMETERS, RADIUS, parse, summarize

SLICE = 0.25
LIMIT = 1.4
INK = "#263244"
MUTED = "#546478"


def in_slice(cell):
    return abs(cell[2] - SLICE) < cell[5] / 2


def draw(path, frames, verdict):
    initial = frames[0][0][2]
    cohort = [i for i, row in enumerate(initial) if math.hypot(*row[:3]) < PARAMETERS["core_radius"]]
    cells = [c for run in frames for _, _, rows in run for c in rows if in_slice(c)]
    density = LogNorm(vmin=min(c[8] for c in cells), vmax=max(c[8] for c in cells))
    cmap = matplotlib.colormaps["viridis"]
    plt.rcParams.update({"font.family": "DejaVu Sans", "axes.labelcolor": INK,
                         "xtick.color": MUTED, "ytick.color": MUTED})
    for i, pair in enumerate(zip(*frames)):
        time = pair[0][0] / verdict["end_code_time"] * verdict["end_kyr"]
        fig = plt.figure(figsize=(12.8, 7.2), dpi=100, facecolor="#f5f7fb")
        fig.text(0.06, 0.931, "A molecular cloud on a moving Voronoi mesh",
                 fontsize=23, weight="bold", color=INK)
        fig.text(0.06, 0.882, f"100 moving Voronoi cells   •   1,000 M☉ cloud   •   "
                 f"1000 K initially   •   {time:.2f} kyr elapsed", fontsize=12, color=MUTED)
        for j, (name, (_, steps, rows)) in enumerate(zip(("Self-gravity", "Gravity off"), pair)):
            left = (0.07, 0.51)[j]
            ax = fig.add_axes((left, 0.235, 0.36, 0.56), facecolor="#152234")
            points = [c for c in rows if in_slice(c)]
            polygons = [
                Rectangle(((c[0] - c[3] / 2) * RADIUS, (c[1] - c[4] / 2) * RADIUS),
                          c[3] * RADIUS, c[4] * RADIUS)
                for c in points
            ]
            mesh = PatchCollection(polygons, facecolor=cmap(density([c[8] for c in points])),
                                   edgecolor="#e4edfa", linewidth=0.8)
            ax.add_collection(mesh)
            ax.add_patch(Circle((0, 0), RADIUS * math.sqrt(1 - SLICE**2),
                                fill=False, ls=(0, (5, 6)), lw=1.1, ec="#eef6ff", alpha=0.78))
            ax.set(xlim=(-LIMIT * RADIUS, LIMIT * RADIUS), ylim=(-LIMIT * RADIUS, LIMIT * RADIUS),
                   aspect="equal", xlabel="x (pc)", ylabel="y (pc)")
            ax.set_xticks([-0.1, 0, 0.1])
            ax.set_yticks([-0.1, 0, 0.1])
            ax.xaxis.set_major_formatter(FormatStrFormatter("%.1f"))
            ax.yaxis.set_major_formatter(FormatStrFormatter("%.1f"))
            ax.set_title(name, loc="left", fontsize=15, color=INK, weight="bold", pad=10)
            for border in ax.spines.values():
                border.set_color("#8898ad")
            core = summarize(rows, cohort)
            change = 100 * (core["core_mean_volume"] / summarize(initial, cohort)["core_mean_volume"] - 1)
            lo, hi = core["core_temperature_k"]
            fig.text(left + 0.02, 0.116, f"Mean core cell volume {change:+.1f}%   •   {steps} steps",
                     fontsize=10.4, color=INK, weight="bold")
            fig.text(left + 0.02, 0.084, f"Core temperature {lo:,.0f}–{hi:,.0f} K",
                     fontsize=10.4, color=MUTED)
        cax = fig.add_axes((0.869, 0.266, 0.017, 0.492))
        bar = fig.colorbar(matplotlib.cm.ScalarMappable(norm=density, cmap=cmap),
                           cax=cax, format=LogFormatterMathtext(10))
        bar.set_label("Density  [10³ M☉ / (0.1 pc)³]", color=INK, labelpad=10)
        fig.text(0.06, 0.026, "Slice at z = +0.025 pc through the periodic box. "
                 "Dashed circle marks the initial cloud boundary in this slice.",
                 color=MUTED, fontsize=9)
        fig.savefig(path / f"{i:03d}.png")
        plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", required=True, type=Path)
    parser.add_argument("--verdict", required=True, type=Path)
    parser.add_argument("--one-free-fall-time", action="store_true")
    parser.add_argument("gravity", type=Path)
    parser.add_argument("control", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    saved = json.loads(args.verdict.read_bytes())
    if not saved["passed"]:
        raise SystemExit("Movie delivery requires a passing paired verdict")
    reducer = "check_one_tff.py" if args.one_free_fall_time else "check.py"
    reduction = subprocess.check_output(
        [sys.executable, Path(__file__).with_name(reducer), "--preflight", args.preflight,
         args.gravity, args.control]
    )
    verdict = json.loads(reduction)
    if verdict != saved:
        raise ValueError("Snapshot records do not reproduce the accepted gate verdict")
    frames = [parse(case, allow_midpoint=args.one_free_fall_time)[2]
              for case in (args.gravity, args.control)]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="gas-cloud-frames-") as work:
        path = Path(work)
        draw(path, frames, verdict)
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-n", "-framerate", "4",
                        "-i", path / "%03d.png", "-vf",
                        "fps=24,tpad=start_mode=clone:start_duration=0.75:stop_mode=clone:stop_duration=2",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                        args.output], check=True)


if __name__ == "__main__":
    main()
