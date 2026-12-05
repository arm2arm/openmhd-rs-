"""Render the signed field differences in the verified Athena++ midplanes."""

import argparse
import io
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


FIELDS = {
    "blast": (("dens", r"Density $\rho$"),
              ("press", "Gas pressure"), ("Etot", "Total energy density")),
    "vortex": (("magnetic_energy", "Magnetic energy density"),),
}

TITLES = {
    "blast": "Periodic blast · timestep sensitivity",
    "vortex": "Periodic Orszag–Tang vortex · spatial sensitivity",
}


def plot(data, label):
    reference, extension = data["data"]
    left, right = reference["midplane"], extension["midplane"]
    expected = {key for key, _ in FIELDS[label]}
    if (left["z_interval"] != right["z_interval"]
            or left["grid_size"] != right["grid_size"]
            or any((entry["row_axis"], entry["column_axis"]) != ("y", "x")
                   or set(entry["fields"]) != expected for entry in (left, right))):
        raise ValueError("the maps must share the same Cartesian axes, slab and fields")
    n = left["grid_size"]
    count = len(FIELDS[label])
    figure, axes = plt.subplots(count, 3, figsize=(10.5, 1 + 3.4*count),
                               layout="constrained", squeeze=False)
    headings = [f"Athena++ · {entry['case']['n']}³" for entry in (reference, extension)]
    if label == "blast":
        headings = [f"{title} · CFL {entry['case']['cfl_number']}"
                    for title, entry in zip(headings, (reference, extension))]
    for i, (key, name) in enumerate(FIELDS[label]):
        a, b = (np.asarray(origin["fields"][key], dtype=float) for origin in (left, right))
        if any(s.shape != (n, n) or not np.isfinite(s).all() for s in (a, b)):
            raise ValueError("incomplete or nonfinite midplane")
        low = min(a.min(), b.min())
        high = max(a.max(), b.max())
        delta = b-a
        bound = np.abs(delta).max()
        bound = bound if bound > 0 else np.finfo(float).eps * max(1., abs(low), abs(high))
        first, second, difference = axes[i]
        common = dict(extent=(0., 1., 0., 1.), origin="lower", interpolation="nearest")
        image = first.imshow(a, cmap="viridis", vmin=low, vmax=high, **common)
        second.imshow(b, cmap="viridis", vmin=low, vmax=high, **common)
        change = difference.imshow(delta, cmap="RdBu_r", vmin=-bound, vmax=bound, **common)
        figure.colorbar(image, ax=[first, second], shrink=0.8, label=name)
        figure.colorbar(change, ax=difference, shrink=0.8, label="Signed difference")
        first.set_ylabel("y")
        for ax in axes[i]:
            ax.set(xticks=(0., 0.5, 1.), yticks=(0., 0.5, 1.))
            if i == count - 1:
                ax.set_xlabel("x")
    for ax, title in zip(axes[0], (*headings, "Right minus left")):
        ax.set_title(title, fontsize=11, loc="left")
    lower, upper = left["z_interval"]
    time = extension["endpoint"]["time"]
    figure.suptitle(f"{TITLES[label]}\n"
                    f"t = {time:g}   ·   {n}³ common cells   ·   average over {lower:g} ≤ z ≤ {upper:g}",
                    fontsize=13)
    return figure


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replay", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    measured = json.loads(args.replay.read_bytes())
    if (measured["schema"] != "openmhd-c03-ct-midplane-reference-replay-v1"
            or measured["physical_C03"] is not False
            or set(measured["comparisons"]) != set(FIELDS)
            or any(entry["exact_statistics_replay"] is not True for entry in measured["comparisons"].values())):
        raise ValueError("the matched CT-only reference replay is required")
    args.output.mkdir(parents=True, exist_ok=True)
    for label, data in measured["comparisons"].items():
        figure = plot(data, label)
        image = io.BytesIO()
        figure.savefig(image, format="png", dpi=160, facecolor="white", metadata={"Software": "OpenMHD-RS"})
        plt.close(figure)
        with (args.output/f"ct-{label}-midplane.png").open("xb") as target:
            target.write(image.getvalue())


if __name__ == "__main__":
    main()
