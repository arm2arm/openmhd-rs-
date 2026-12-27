"""Draw the archived laboratory-frame planes without access to the raw C03 runs."""
import argparse
import hashlib
import json
from pathlib import Path
import platform

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm, Normalize
from matplotlib.ticker import MaxNLocator
import numpy as np


ROWS = {
    "blast": ("dens", "press", "magnetic_energy", "kinetic_energy"),
    "vortex": ("magnetic_energy", "dens"),
}
FIELDS = {
    "dens": ("Density", "viridis"),
    "press": ("Gas pressure", "inferno"),
    "magnetic_energy": ("Magnetic energy density", "cividis"),
    "kinetic_energy": ("Kinetic energy density", "magma"),
}
LOG_TICKS = {
    "blast": {"press": (.5, 1, 2, 5, 10, 20, 40), "kinetic_energy": (.1, .3, 1, 3, 10, 30)},
    "vortex": {"magnetic_energy": (.001, .003, .01, .03, .1, .3)},
}
UNDER = "#dce4ec"
INK = "#162e40"
MUTED = "#456172"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def draw(family, planes, path, log=False):
    rows = LOG_TICKS[family] if log else ROWS[family]
    if family == "blast":
        title, location, vertical = "Periodic magnetic blast", "t = 0.02     /     x–z plane at y = 0.5", "z"
    else:
        title, location, vertical = "Orszag–Tang vortex", "t = 1     /     x–y plane at z = 0.5", "y"
    side, pitch = 3.14, 3.36
    width, height = 12.22, 1.65 + len(rows) * pitch + .82
    fig = plt.figure(figsize=(width, height), facecolor="white")
    x0 = 1.04
    fig.text(.035, 1 - .45/height, title, size=21, weight="bold", va="center")
    subtitle = location + "     /     Laboratory frame     /     Code units"
    if log:
        subtitle += "     /     Logarithmic scale"
    fig.text(.035, 1 - .87/height, subtitle, size=12, color=MUTED, va="center")
    for j, header in enumerate(("Athena++ CT  128³ → 64³", "Drift  ·  fixed 64³", "Drift  ·  rigid 64³")):
        fig.text((x0 + pitch*j + side/2)/width, 1 - 1.38/height, header, weight="bold",
                 ha="center", va="center", size=12)
    record = dict(scale="log" if log else "linear", limits={})
    if log:
        record.update(under_color=UNDER, pixels_below_minimum={})
    for i, key in enumerate(rows):
        values = planes[family + "_" + key]
        label, cmap = FIELDS[key]
        if log:
            ticks = LOG_TICKS[family][key]
            lo, hi = ticks[0], ticks[-1]
            if not (0 < values.min() <= values.max() <= hi):
                raise ValueError(f"{family} {key} has a nonpositive or over-range value")
            record["pixels_below_minimum"][key] = (values < lo).sum(axis=(1, 2)).tolist()
            norm = LogNorm(vmin=lo, vmax=hi, clip=False)
            cmap = plt.get_cmap(cmap).with_extremes(under=UNDER)
        else:
            lo, hi = float(values.min()), float(values.max())
            norm = Normalize(vmin=lo, vmax=hi)
        record["limits"][key] = [lo, hi]
        bottom = height - 1.65 - side - pitch*i
        fig.text(.22/width, (bottom + side/2)/height, label, size=12, weight="bold",
                 rotation=90, ha="center", va="center")
        for j, field in enumerate(values):
            left = x0 + j*pitch
            ax = fig.add_axes([left/width, bottom/height, side/width, side/height])
            image = ax.imshow(field, origin="lower", extent=(0, 1, 0, 1), interpolation="none",
                              cmap=cmap, norm=norm)
            ax.set_frame_on(False)
            ax.tick_params(length=0, labelsize=10, pad=4, colors=MUTED)
            ax.set_yticks([])
            ax.set_xticks([])
            if j == 0:
                ax.set_yticks([0., .5, 1.], ["0", "0.5", "1"])
                ax.set_ylabel(vertical, labelpad=3, color=MUTED)
            if i == len(rows) - 1:
                ax.set_xticks([0., .5, 1.], ["0", "0.5", "1"])
                ax.set_xlabel("x", labelpad=1, color=MUTED)
        cax = fig.add_axes([(left + side + .19)/width, bottom/height, .13/width, side/height])
        bar = fig.colorbar(image, cax=cax, extend="min" if log else "neither", extendrect=True)
        if log:
            bar.set_ticks(ticks, labels=[f"{t:g}" for t in ticks])
            bar.minorticks_off()
        else:
            bar.locator = MaxNLocator(nbins=5)
            bar.update_ticks()
        bar.outline.set_visible(False)
        bar.ax.tick_params(length=0, pad=5, labelsize=10, colors=MUTED)
    note = "Mean of the two central layers on a 64³ grid. "
    note += ("Grey marks values below the lowest labelled tick." if log else
             "Each row uses one linear colour scale.")
    fig.text(.035, .21/height, note, va="center", size=11, color=MUTED)
    fig.savefig(path, dpi=160)
    plt.close(fig)
    record["sha256"] = digest(path)
    return record


def render(source, output):
    receipt = json.loads((source / "reduction.json").read_bytes())
    archive = source / "planes.npz"
    if receipt["order"] != ["ct128", "fixed", "rigid"] or digest(archive) != receipt["planes"]["sha256"]:
        raise ValueError("unexpected archive or case order")
    output.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": INK, "axes.labelsize": 11})
    record = dict(python=platform.python_version(), numpy=np.__version__, matplotlib=matplotlib.__version__,
                  planes_sha256=digest(archive), reduction_sha256=digest(source / "reduction.json"))
    with np.load(archive, allow_pickle=False) as planes:
        for family in ROWS:
            for log in (False, True):
                name = family + ("-log" if log else "")
                record[name] = draw(family, planes, output / (name + ".png"), log)
    (output / "display.json").write_text(json.dumps(record, sort_keys=True, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="directory with planes.npz and reduction.json")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.source, args.output)
