"""Figures of the 32³, 64³ and 128³ boxes with gas and dark matter. Run from paper/final:

    python3 figures/make_box.py [MAPS.npz]

The curves come from data/gas-dark-box-*.json, written by
benchmarks/cosmology/gas-box/judge.py. The maps show the 128³ box and need its states,
which are not in the repository. Needs NumPy and Matplotlib.
"""

import json
import sys

import numpy as np
from make_v6 import BLUE, HERE, INK, ROOT, SOFT, plt, save
from matplotlib.colors import LinearSegmentedColormap, LogNorm
from matplotlib.lines import Line2D

VIOLET = "#6a4ce2"
WIDTH = 50.0
# 10^10 Msun/h per (Mpc/h)^3
MATTER = 0.308 * 3 * 100.0**2 / (8 * np.pi * 43.0187083681447)
BARYONS = 0.0482 / 0.308


STYLES = {32: dict(ls=":", lw=1.1), 64: dict(ls="--", lw=1.2), 128: dict(ls="-", lw=1.8)}
GREYS = {32: "#f6f6f6", 64: "#ebebeb", 128: "#dcdcdc"}


def curves():
    figure, (left, right) = plt.subplots(1, 2, figsize=(7.1, 2.9), layout="constrained")
    left.axhline(1, color="#bbbbbb", lw=0.8)
    for side, style in STYLES.items():
        data = json.loads((ROOT / f"paper/final/data/gas-dark-box-{side}.json").read_text())
        k = np.array(data["k"])
        seen = k < np.pi * side / WIDTH
        left.plot(k[seen], (np.array(data["power_all"]) / data["power_dark_alone"])[seen], color=VIOLET, **style)
        left.plot(k[seen], (np.array(data["power_gas"]) / data["power_dark"])[seen], color=BLUE, **style)
        r = np.array(data["halo"]["profile"]["r"])
        for name, color, share in (("dark", VIOLET, 1 - BARYONS), ("gas", BLUE, BARYONS)):
            y = np.array(data["halo"]["profile"][name]) / (MATTER * share)
            use = (r > 0.06) & (y > 0)
            right.plot(r[use], y[use], color=color, **style)
        blur = 2.8 * 0.04 * WIDTH / side
        right.axvspan(0.05, blur, color=GREYS[side], lw=0)
        if side == 128:
            right.axvline(data["halo"]["r200_comoving"], color="#999999", lw=0.8)
            right.text(data["halo"]["r200_comoving"] * 1.06, 1.5e4, "$r_{200}$", color=SOFT)
    left.text(4, 1.052, "all matter / box without gas", ha="right")
    left.text(0.16, 0.92, "gas / dark matter")
    left.set(xscale="log", ylim=(0.72, 1.08), xlabel=r"$k$ ($h$/Mpc)", ylabel="ratio of power", title="Clustering at $z=0$")
    left.set_xticks([0.2, 0.5, 1, 2, 4], ["0.2", "0.5", "1", "2", "4"])
    left.minorticks_off()
    lines = [Line2D([], [], color=INK, label=f"${side}^3$", **STYLES[side]) for side in (128, 64, 32)]
    left.legend(handles=lines, loc="lower left")
    right.set(xscale="log", yscale="log", xlim=(0.06, 1.5), ylim=(2, 6e4), xlabel=r"radius (Mpc/$h$)",
              ylabel="density / its cosmic mean", title="Largest halo at $z=0$")
    right.set_xticks([0.1, 0.2, 0.5, 1], ["0.1", "0.2", "0.5", "1"])
    right.minorticks_off()
    right.legend(handles=[Line2D([], [], color=c, lw=1.8, label=n) for n, c in (("dark matter", VIOLET), ("gas", BLUE))],
                 loc="lower left")
    save(figure, "v9_gas_box_curves.pdf")


def maps(path):
    data = np.load(path)
    shades = lambda colors: LinearSegmentedColormap.from_list("", ["#ffffff", *colors])
    rows = (("d", "dark matter", "density / mean", ("#cfc5f7", VIOLET, "#1d0f5c"), LogNorm(0.2, 50)),
            ("g", "gas", "density / mean", ("#b9d6f8", BLUE, "#062a57"), LogNorm(0.2, 50)),
            ("T", "gas temperature", "K", ("#fbcdb3", "#f47230", "#5c1f02"), LogNorm(1e3, 2e7)))
    with plt.rc_context({"axes.grid": False, "axes.spines.top": True, "axes.spines.right": True,
                         "axes.titlelocation": "center"}):
        figure, panels = plt.subplots(3, 3, figsize=(7.1, 6.6), layout="constrained")
        for line, (key, name, unit, colors, norm) in zip(panels, rows):
            for panel, (epoch, z) in zip(line, (("0.1667", 5), ("0.3333", 2), ("1.0000", 0))):
                image = panel.imshow(data[key + epoch].T, origin="lower", extent=(0, WIDTH, 0, WIDTH),
                                     cmap=shades(colors), norm=norm, interpolation="nearest")
                panel.set(xticks=[0, 25, 50], yticks=[0, 25, 50])
                panel.tick_params(length=0, labelleft=z == 5, labelbottom=key == "T")
                if key == "d":
                    panel.set_title(f"$z={z}$")
                if key == "T":
                    panel.set_xlabel(r"Mpc/$h$")
            line[0].set_ylabel(f"{name}\n" + r"Mpc/$h$")
            bar = figure.colorbar(image, ax=line, shrink=0.9, pad=0.01, extend="both")
            bar.set_label(unit)
            bar.outline.set_visible(False)
        figure.savefig(HERE / "v9_gas_box_maps.png", dpi=220, bbox_inches="tight", pad_inches=0.02)
        plt.close(figure)


if __name__ == "__main__":
    curves()
    if len(sys.argv) > 1:
        maps(sys.argv[1])
