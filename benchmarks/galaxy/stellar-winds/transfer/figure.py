"""Plot measured linear surface luminosities. Display smoothing is never used in budgets."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
import numpy as np
from scipy.ndimage import gaussian_filter


def figure(folder, path):
    bg, ink, faint = "#0a101d", "#f0f3f9", "#b8c5d5"
    plt.rcParams.update({"font.family":"DejaVu Sans", "text.color":ink, "axes.labelcolor":ink,
                         "ytick.color":faint, "xtick.color":faint, "axes.edgecolor":bg})
    fig = plt.figure(figsize=(12, 10), facecolor=bg)
    fig.text(.067, .943, "How dust redirects stellar light", size=22, weight="bold")
    fig.text(.068, .91, "500 Myr     /     30 kpc across     /     250 pc pixels     /     "
             "Gaussian display smoothing   σ = 0.25 kpc", color=faint, size=11)
    left = .068
    width = .218
    for j, title in enumerate(("Direct", "Scattered", "Direct + scattered", "Thermal emission")):
        fig.text(left+j*.228, .864, title, size=13, weight="bold")
    norms = (LogNorm(1e-9,1e-6,clip=True), LogNorm(1e6,1e10,clip=True))
    for k, case in enumerate(("kinetic","thermal")):
        bottom = .485-k*.377
        fig.text(.032, bottom+width*.8, ("With winds","Thermal feedback")[k],
                 size=13, weight="bold", rotation=90, ha="center", va="center")
        for view in ("face","edge"):
            with np.load(folder/f"{case}-{view}.npz") as a:
                maps = [a[key][:,:,0] for key in
                        ("direct_lnu_per_kpc2","scattered_lnu_per_kpc2","lnu_per_kpc2")]
                maps.append(a["thermal_lsun_per_kpc2"])
            y = bottom+(width*.4+.009 if view == "face" else 0)
            h = width*(1.2 if view == "face" else .4)
            for j, raw in enumerate(maps):
                ax=fig.add_axes((left+j*.228, y, width, h))
                field = gaussian_filter(raw, 1., mode="constant")
                im=ax.imshow(field, norm=norms[int(j==3)], cmap="inferno" if j==3 else "magma",
                             interpolation="nearest", origin="upper")
                ax.set_axis_off()
                if k==0 and view=="face":
                    if j==0:
                        optical=im
                    if j==3:
                        thermal=im
                if j==0 and view=="face":
                    ax.plot([5,25],[112,112],color=ink,lw=2)
                    ax.text(5,108,"5 kpc",fontsize=9)
    for x, w, im, ticks, label in (
            (left, .655, optical, [1e-9,1e-8,1e-7,1e-6], "F555W   ·   L☉ Hz⁻¹ kpc⁻²"),
            (left+3*.228, width, thermal, [1e6,1e8,1e10], "Dust   ·   L☉ kpc⁻²")):
        bar = fig.colorbar(im, cax=fig.add_axes((x,.077,w,.012)), orientation="horizontal",
                           ticks=ticks)
        bar.ax.tick_params(which="minor", length=0)
        bar.ax.tick_params(labelsize=9)
        bar.set_label(label, size=10, labelpad=3)
    fig.savefig(path, dpi=140, facecolor=bg)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("maps",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    figure(args.maps,args.output)
