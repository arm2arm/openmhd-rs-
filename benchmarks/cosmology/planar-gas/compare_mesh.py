"""Measure cell concentration at z=0 with and without conservative insertion."""
from pathlib import Path
import argparse
import json

import matplotlib.pyplot as plt
import numpy as np

from frames import L, frames, require
from plot_gas import DARK, WHITE, PALE, SKY, cells, digest, legend, limits, setup, window


def final(archive, case, rec):
    path = archive/(case+"-frames.gz")
    require(digest(path) == rec["samples_sha256"], "sample digest")
    s = list(frames(path, rec["sample_indices"]))[-1]
    s.check(64)
    require(s.a == 1 and len(s.x) == rec["final_cells"] and
            abs(s.density.max()/rec["history"][-1]["peak"]-1) < 1e-12, "wrong sample")
    return s


def compare(archive, out):
    report = json.loads((archive/"report.json").read_bytes())
    require(report["passed"], "failed control")
    cases = report["cases"]
    titles = {"fixed": "Moving mesh, fixed count", "adaptive": "Moving mesh with insertion",
              "half": "Insertion, halved step cap"}
    require(len({cases[k]["run"]["initial_sha256"] for k in titles}) == 1, "initial conditions")
    snapshots = {k: final(archive, k, cases[k]) for k in titles}
    # Select once from the primary run. All three panels use this same window.
    center, _ = window(snapshots["adaptive"])
    span = 2.
    norm = limits(cases["adaptive"])
    w, h = 15.2, 7.2
    fig = plt.figure(figsize=(w, h), facecolor=DARK)
    fig.text(.042, .915, "How much resolution does gas refinement add?", color=WHITE,
             size=21, weight="bold")
    fig.text(.042, .848, "Same 2 Mpc/h square at z = 0    /    Predictive Lloyd motion in all runs"
             "    /    Gravity grid spacing stays at 0.781 Mpc/h", color=PALE, size=12)
    for j, (name, title) in enumerate(titles.items()):
        s = snapshots[name]
        inside = (np.abs((s.x-center+L/2) % L-L/2) < span/2).all(axis=1)
        n = int(inside.sum())
        inserted = int((s.born[inside] > 0).sum())
        median = np.median(np.sqrt(s.area[inside]))
        print(name, "center", center, "sites", n, "inserted", inserted, "median sqrt(area)", median)
        left = (.63+j*4.86)/w
        ax = fig.add_axes([left, 1.01/h, 4.38/w, 4.38/h])
        setup(ax, center, span, True, j > 0)
        cells(ax, s, center, span, norm, True)
        ax.set_title(title, fontsize=14, loc="left", pad=27, weight="bold", color=WHITE)
        fig.text(left, .773, f"{n} sites    /    Median √area = {1000*median:.0f} kpc/h",
                 color=SKY, size=11)
    legend(fig, norm, .05)
    out.mkdir(exist_ok=True, parents=True)
    fig.savefig(out/"refinement.png", dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    compare(args.archive, args.out)
