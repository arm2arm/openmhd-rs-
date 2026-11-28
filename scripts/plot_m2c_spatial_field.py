"""Draw the measured and analytic magnetic field on three periodic Voronoi cell layers."""
import argparse
import gzip
import hashlib
import json
import tarfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.cm import ScalarMappable
from matplotlib.colors import Normalize


def read_cells(packet, field):
    with tarfile.open(packet, "r:gz") as archive:
        selected = []
        for name in archive.getnames():
            if name.endswith("/native.json"):
                case = json.load(archive.extractfile(name))
                args = case["case"]["args"]
                if args[:2] == [field, "deforming"] and int(args[2]) == 2 * int(args[4]):
                    selected.append((name.rsplit("/", 1)[0], case))
        if len(selected) != 1:
            raise ValueError("expected one registered primary trajectory")
        key, native = selected[0]
        report = json.load(archive.extractfile(key + "/review/metrics.json"))
        if not report["checks_pass"] or report["input"]["case"] != native["case"]:
            raise ValueError("unverified field reference or inconsistent trajectory")
        n = int(native["case"]["args"][4])
        raw = gzip.decompress(archive.extractfile(key + "/stdout.gz").read())
        if hashlib.sha256(raw).hexdigest() != native["stdout_sha256"]:
            raise ValueError("unexpected native stdout")
    rows = np.array([line.split()[1:] for line in raw.splitlines() if line.startswith(b"FINAL ")], dtype=float)
    if rows.shape != (n**3, 36) or not np.array_equal(rows[:, 0], np.arange(n**3)):
        raise ValueError("incomplete final cell inventory")
    # Native storage makes x the fastest varying index. Use (x, y, z) below.
    cube = rows.reshape(n, n, n, 36).transpose(2, 1, 0, 3)
    edges = []
    for axis in range(3):
        take = [0, 0, 0]
        take[axis] = slice(None)
        line = cube[tuple(take)]
        center, width = line[:, 2 + axis], line[:, 30 + axis]
        low, high = center - width/2, center + width/2
        if not np.all(width > 0) or not np.allclose(high[:-1], low[1:], rtol=0, atol=1e-12):
            raise ValueError("inconsistent moving cell boundaries")
        edges.append(np.r_[low, high[-1]])
    return edges, cube[:, :, :, 16], cube[:, :, :, 26]


def cube_panel(ax, edges, values, colors):
    # Show cell averages for the visible x+, y- and z+ boundary layers.
    for axis, side in [(0, -1), (1, 0), (2, -1)]:
        u, v = [k for k in range(3) if k != axis]
        a, b = np.meshgrid(edges[u], edges[v], indexing="ij")
        coordinates = [None, None, None]
        coordinates[u], coordinates[v] = a, b
        coordinates[axis] = np.full_like(a, edges[axis][side])
        layer = np.take(values, side, axis=axis)
        ax.plot_surface(*coordinates, facecolors=colors.to_rgba(layer), rstride=1, cstride=1,
                        shade=False, antialiased=False, linewidth=0)
    for axis in range(3):
        for u in (0, -1):
            for v in (0, -1):
                index = [u, v]
                ends = []
                for edge in (0, -1):
                    indices = index.copy()
                    indices.insert(axis, edge)
                    ends.append([x[i] for x, i in zip(edges, indices)])
                ax.plot(*zip(*ends), color="#1b2935", alpha=.4, linewidth=.5)
    ax.set(xlabel="x", ylabel="y", zlabel="z")
    for x in (ax.xaxis, ax.yaxis, ax.zaxis):
        x.set_ticks([.25, .5, .75])
        x.set_pane_color((1, 1, 1, 0))
        x.set_tick_params(labelsize=7, pad=0)
    ax.set(xlim=(edges[0][0], edges[0][-1]), ylim=(edges[1][0], edges[1][-1]),
           zlim=(edges[2][0], edges[2][-1]))
    ax.set_box_aspect((1, 1, 1), zoom=.96)
    ax.view_init(elev=23, azim=-58)
    ax.set_proj_type("ortho")
    ax.grid(False)


def plot(packet, destination, mode="advection"):
    edges, field, reference = read_cells(packet, mode)
    diff = field - reference
    maximum = max(np.abs(reference).max(), np.abs(field).max())
    residual = np.abs(diff).max()
    if maximum <= 0 or residual <= 0:
        raise ValueError("expected nonuniform measured field and a resolved comparison")
    shared = ScalarMappable(norm=Normalize(-maximum, maximum), cmap="RdBu_r")
    signed = ScalarMappable(norm=Normalize(-residual, residual), cmap="PuOr_r")
    fig = plt.figure(figsize=(10.2, 4.4))
    layout = fig.add_gridspec(1, 3, left=.025, right=.978, bottom=.18, top=.82, wspace=.05)
    panels = [fig.add_subplot(cell, projection="3d") for cell in layout]
    for ax, column, title, colors in zip(panels, (field, reference, diff),
            ("Evolved field", "Analytic cell average", "Signed difference"), (shared, shared, signed)):
        cube_panel(ax, edges, column, colors)
        ax.set_title(title, fontsize=12, pad=4, color="#182935")
    for colors, box, label in [(shared, [.16, .115, .37, .023], r"$B_z$  (code units)"),
                               (signed, [.71, .115, .235, .023], r"$B_z - B_{z,\mathrm{analytic}}$  (code units)")]:
        cb = fig.colorbar(colors, cax=fig.add_axes(box), orientation="horizontal",
                          ticks=np.linspace(colors.norm.vmin, colors.norm.vmax, 3), format="%.2g")
        cb.outline.set_visible(False)
        cb.ax.tick_params(labelsize=8, length=2)
        cb.set_label(label, fontsize=9)
    name = "Stationary helix" if mode == "stationary" else "Force-free helix"
    fig.suptitle(f"{name} on a moving {field.shape[0]}³ Voronoi mesh",
                 fontsize=17, color="#182935", y=.96)
    fig.savefig(destination, dpi=180, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path, help="published level-N.tar.gz with both native trajectories")
    parser.add_argument("output", type=Path)
    parser.add_argument("--field", choices=("advection", "stationary"), default="advection")
    args = parser.parse_args()
    plot(args.packet, args.output, args.field)
