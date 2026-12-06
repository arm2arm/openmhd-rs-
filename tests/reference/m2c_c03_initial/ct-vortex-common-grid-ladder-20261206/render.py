"""Plot the completed CT vortex reference hierarchy on the same Cartesian cells."""

import json
from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize, TwoSlopeNorm
import numpy as np


def main(report, output):
    result = json.loads(report.read_bytes())
    if (result["schema"] != "m2c-c03-vortex-matched-ct-common-grid-reference-v1"
            or result["time"] != 1.0 or result["moving_mhd_evolved"] is not False):
        raise ValueError("the completed independent CT vortex report")
    grid = result["common_grids"]["16"]
    levels = (32, 64, 128)
    arrays = [np.asarray(grid["midplanes"][str(n)]["fields"]["magnetic_energy"]) for n in levels]
    if any(field.shape != (16, 16) or not np.isfinite(field).all() for field in arrays):
        raise ValueError("the plotted arrays use one complete common midplane")
    differences = [arrays[1] - arrays[0], arrays[2] - arrays[1]]
    largest = max(abs(field).max() for field in differences)
    absolute = Normalize(vmin=0.0, vmax=max(field.max() for field in arrays))
    signed = TwoSlopeNorm(vmin=-largest, vcenter=0.0, vmax=largest)
    figure = plt.figure(figsize=(10.5, 7.1), layout="constrained")
    layout = figure.add_gridspec(3, 4, width_ratios=(1, 1, 1, 0.055), height_ratios=(1, 1, 0.07))
    top = [figure.add_subplot(layout[0, i]) for i in range(3)]
    bottom = [figure.add_subplot(layout[1, i]) for i in range(2)]
    figure.suptitle(
        "Orszag–Tang vortex at $t=1$\nIndependent CT references on a common 16³ grid",
        fontsize=15,
    )

    def photograph(axis, data, cmap, scale):
        chart = axis.imshow(data, cmap=cmap, norm=scale, origin="lower", extent=(0, 1, 0, 1),
                            interpolation="nearest", aspect="equal")
        axis.set(xticks=(0.0, 0.5, 1.0), yticks=(0.0, 0.5, 1.0))
        return chart

    for n, axis, field in zip(levels, top, arrays):
        displayed = photograph(axis, field, "magma", absolute)
        axis.set_title(f"CT {n}³")
        axis.tick_params(labelbottom=False)
    top[0].set_ylabel("$y$")
    for axis in top[1:]:
        axis.tick_params(labelleft=False)
    figure.colorbar(displayed, cax=figure.add_subplot(layout[0, 3]),
                    label=r"Magnetic energy density, $|B|^2/2$")

    for axis, field, name in zip(bottom, differences, ("64³ − 32³", "128³ − 64³")):
        signed_image = photograph(axis, field, "RdBu_r", signed)
        axis.set_title(name)
        axis.set_xlabel("$x$")
    bottom[0].set_ylabel("$y$")
    bottom[1].tick_params(labelleft=False)
    figure.colorbar(signed_image, cax=figure.add_subplot(layout[2, :2]),
                    orientation="horizontal", label="Signed magnetic energy-density difference")

    labels = ["Density", "Pressure", "Magnetic\nvector", "Total\nenergy"]
    fields = ("dens", "press", "magnetic_vector", "Etot")
    low = grid["spatial"]["32_to_64"]["observed_l1"]
    high = grid["spatial"]["64_to_128"]["observed_l1"]
    times = grid["timestep"]["observed_l1"]
    horizontal = np.arange(len(fields))
    summary = figure.add_subplot(layout[1, 2])
    summary.plot(horizontal, [high[k]/low[k] for k in fields], "o-", color="#345887",
                 label="Fine / coarse spatial")
    summary.plot(horizontal, [times[k]/high[k] for k in fields], "s-", color="#c85a47",
                 label="Half-CFL / fine spatial")
    summary.set_xticks(horizontal, labels=labels, fontsize=8)
    summary.set_yscale("log")
    summary.set_ylim(0.01, 2.6)
    summary.axhline(1.0, color="#414952", linewidth=0.85)
    summary.set_title("$L_1$ difference ratios")
    summary.legend(loc="upper center", fontsize=7, frameon=False)
    figure.savefig(output, dpi=180, facecolor="white")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
