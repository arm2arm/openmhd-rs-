"""Central planes of the C03 64^3 endpoints beside the Athena++ CT reference.

``extract`` reads one fixed-mesh C03 run folder (``stitched.txt`` with its
endpoint snapshot) and one CT endpoint table. It writes the planes shown in
Springel, Mayer & Pakmor Fig. 12 (blast, xz-plane through the y midpoint) and
Fig. 16 (vortex, z midplane) to an ``.npz`` file. The CT table is restricted by
exact 2^3 cell means to the C03 grid. Planes on a face between two cell
layers average those two layers. ``plot`` draws the extracted planes.
``history`` draws the vortex minimum pressure per step from the per-stage
histories written by ``report/dump_common.py``. ``replay`` draws the failing
cell of the rigid vortex replay from ``diagnose_rigid_vortex.py`` output.
Qualitative only: the gates use the registered common-grid L1 reducer.
"""

import argparse
import gzip
import json
from pathlib import Path

import numpy as np

from c03_run import canonical_index, final_cells
from review_c03_fields import ct_endpoint
from review_initial import require
from voronoi_cartesian_remap import CHANNELS

BLAST, VORTEX = "periodic-blast-v1", "periodic-orszag-tang-v1"
TIMES = {BLAST: 0.02, VORTEX: 1.0}
NAMES = ("density", "pressure", "magnetic_energy", "kinetic_energy")
LABELS = {"density": "Density", "pressure": "Gas pressure", "magnetic_energy": "Magnetic energy density",
          "kinetic_energy": "Kinetic energy density"}


def voronoi_fields(folder, n):
    cells, time = final_cells(folder, n)
    out = {name: np.empty((n, n, n)) for name in NAMES}
    h = 1 / n
    for owner, cell in cells.items():
        i = canonical_index(owner, n)
        index = (i % n, i // n % n, i // n**2)
        require(tuple(cell["position"]) == tuple((k + .5) * h for k in index), "fixed Cartesian endpoint")
        rho, momentum, b = cell["density"], np.array(cell["conserved"][1:4]), np.array(cell["magnetic"])
        out["density"][index] = rho
        out["pressure"][index] = cell["pressure"]
        out["magnetic_energy"][index] = .5 * b @ b
        # Conserved words are cell integrals: |P|^2 / (2 M V) is the kinetic energy density.
        out["kinetic_energy"][index] = .5 * momentum @ momentum / (cell["conserved"][0] * cell["volume"])
    return out, time


def ct_fields(table, n, time, cycle, target):
    with gzip.open(table, "rb") as stream:
        field, diagnostics = ct_endpoint(stream, n, time, cycle)
    c = {name: field[..., CHANNELS.index(name)] for name in CHANNELS}
    momentum = np.stack([c["mom1"], c["mom2"], c["mom3"]], axis=-1)
    native = dict(density=c["dens"], pressure=c["press"], magnetic_energy=c["magnetic_energy"],
                  kinetic_energy=.5 * np.sum(momentum**2, axis=-1) / c["dens"])
    factor = n // target
    require(factor * target == n, "CT grid refines the C03 grid")
    restricted = {k: v.reshape(target, factor, target, factor, target, factor).mean(axis=(1, 3, 5))
                  for k, v in native.items()}
    return restricted, diagnostics


def plane(field, fixture):
    """Rows along the vertical plot axis, columns along x."""
    n = field.shape[0]
    m = n // 2
    if fixture == BLAST:  # xz-plane at y = 1/2
        return field[:, m - 1:m + 1, :].mean(axis=1).T
    return field[:, :, m - 1:m + 1].mean(axis=2).T  # xy-plane at z = 1/2


def extract(args):
    fields, time = voronoi_fields(args.run, args.n)
    require(time == TIMES[args.fixture], "registered endpoint time")
    reference, diagnostics = ct_fields(args.table, args.ct_n, time, args.cycle, args.n)
    arrays = {f"c03_{k}": plane(v, args.fixture) for k, v in fields.items()}
    arrays.update({f"ct_{k}": plane(v, args.fixture) for k, v in reference.items()})
    meta = dict(fixture=args.fixture, n=args.n, ct_n=args.ct_n, cycle=args.cycle, time=time,
                ct_native=diagnostics, run=str(args.run.name))
    np.savez_compressed(args.output, meta=json.dumps(meta), **arrays)


def plot(args):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    data = np.load(args.input)
    meta = json.loads(str(data["meta"]))
    fixture = meta["fixture"]
    rows = NAMES if fixture == BLAST else ("magnetic_energy", "density")
    fig, axes = plt.subplots(len(rows), 3, figsize=(11.5, 3.5 * len(rows)), squeeze=False,
                             gridspec_kw=dict(width_ratios=(1, 1.25, 1.25)))
    vertical = "z" if fixture == BLAST else "y"
    where = "y = 1/2" if fixture == BLAST else "z = 1/2"
    title = "Periodic blast" if fixture == BLAST else "Orszag–Tang vortex"
    fig.suptitle(f"{title} · t = {meta['time']:g} · plane {where} · {meta['n']}³ cells\n"
                 f"C03 fixed Voronoi {meta['n']}³ and Athena++ CT {meta['ct_n']}³ restricted to {meta['n']}³")
    extent = (0, 1, 0, 1)
    for row, name in enumerate(rows):
        left, right = data[f"c03_{name}"], data[f"ct_{name}"]
        low, high = min(left.min(), right.min()), max(left.max(), right.max())
        axes[row, 0].imshow(left, origin="lower", extent=extent, vmin=low, vmax=high, cmap="viridis")
        image = axes[row, 1].imshow(right, origin="lower", extent=extent, vmin=low, vmax=high, cmap="viridis")
        fig.colorbar(image, ax=axes[row, 1], label=LABELS[name])
        diff = left - right
        span = float(np.max(np.abs(diff))) or 1.0
        image = axes[row, 2].imshow(diff, origin="lower", extent=extent, vmin=-span, vmax=span, cmap="RdBu_r")
        fig.colorbar(image, ax=axes[row, 2], label="C03 minus CT")
        for col in range(3):
            axes[row, col].set_ylabel(vertical if col == 0 else "")
            axes[row, col].set_xlabel("x" if row == len(rows) - 1 else "")
        if row == 0:
            axes[row, 0].set_title(f"C03 · {meta['n']}³ fixed")
            axes[row, 1].set_title(f"Athena++ CT · {meta['ct_n']}³")
            axes[row, 2].set_title("Difference")
    fig.tight_layout()
    fig.savefig(args.output, dpi=110)


def history(args):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4))
    runs = (("n16-fixed", "16³ fixed", "#9aa5b1"), ("n32-fixed", "32³ fixed", "#5b7083"),
            ("n64-fixed", "64³ fixed", "#1f6feb"), ("n64-rigid", "64³ rigid rest", "#d1242f"))
    for key, label, colour in runs:
        path = args.folder / f"history-vortex-{key}.txt"
        if not path.exists():
            continue
        h = np.loadtxt(path)
        style = "--" if key == "n64-rigid" else "-"
        for ax in axes:
            ax.plot(h[:, 1], h[:, 3], style, color=colour, lw=1.4, label=label)
        if key == "n64-rigid":
            for ax in axes:
                ax.plot(h[-1, 1], h[-1, 3], "x", color=colour, ms=8)
    axes[0].set_yscale("log")
    axes[0].set_xlim(0, 1)
    axes[0].set_title("Minimum pressure over all cells, each corrector stage")
    axes[1].set_xlim(0.16, 0.19)
    axes[1].set_ylim(0, 0.03)
    axes[1].set_title("Detail: the rigid-rest run leaves the fixed runs")
    for ax in axes:
        ax.set_xlabel("t")
        ax.set_ylabel("min p")
        ax.grid(alpha=.3)
    axes[0].legend(frameon=False)
    fig.suptitle("Orszag–Tang vortex: minimum gas pressure (the 64³ rigid run failed in step 1092; × marks step 1091)")
    fig.tight_layout()
    fig.savefig(args.output, dpi=110)


def replay(args):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    report = json.loads(args.input.read_text())
    rows = [r for r in report["history"] if r["stage"] == "corrector"]
    minimum = [m for m in report["minimum_pressure"] if m["stage"] == "corrector"]
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4))
    ax = axes[0]
    ax.plot([r["step"] for r in rows], [r["pressure"] for r in rows], "-", color="#257de0", lw=2,
            label="failing cell (60, 30, 14)")
    ax.plot([m["step"] for m in minimum], [m["value"] for m in minimum], "--", color="#191919", lw=1.4,
            label="minimum over all cells")
    ax.set_yscale("log")
    ax.set_ylabel("p")
    ax.set_title("Pressure at each corrector stage")
    ax.legend(frameon=False)
    ax = axes[1]
    faces = (((-1, 0, 0), "−x face (downwind)", "#257de0"), ((0, 1, 0), "+y face (downwind)", "#f47230"),
             ((1, 0, 0), "+x face (upwind)", "#00b894"), ((0, -1, 0), "−y face (upwind)", "#f2a600"))
    budget = [r for r in rows if "faces" in r]
    steps = [r["step"] for r in budget]
    for normal, label, colour in faces:
        share = [sum(f["internal_magnetic_change"] for f in r["faces"]
                     if tuple(round(x) for x in f["outward_normal"]) == normal) / r["volume"] for r in budget]
        ax.plot(steps, share, "-", color=colour, lw=2, label=label)
    net = [sum(f["internal_magnetic_change"] for f in r["faces"]) / r["volume"] for r in budget]
    ax.plot(steps, net, "-", color="#191919", lw=2.4, label="all six faces")
    ax.axhline(0, color="#999999", lw=0.8)
    ax.set_ylabel("Δ(internal + magnetic) per volume per step")
    ax.set_title("Face shares, linearised about the cell velocity (±z < 1e-4)")
    ax.legend(frameon=False, fontsize=8, ncol=2)
    for ax in axes:
        ax.set_xlabel("step")
        ax.grid(alpha=.3)
    fig.suptitle("Rigid rest vortex replay, steps 1061–1091: where the failing cell's pressure went")
    fig.tight_layout()
    fig.savefig(args.output, dpi=110)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    e = sub.add_parser("extract")
    e.add_argument("fixture", choices=(BLAST, VORTEX))
    e.add_argument("run", type=Path)
    e.add_argument("n", type=int)
    e.add_argument("table", type=Path)
    e.add_argument("ct_n", type=int)
    e.add_argument("cycle", type=int)
    e.add_argument("output", type=Path)
    p = sub.add_parser("plot")
    p.add_argument("input", type=Path)
    p.add_argument("output", type=Path)
    h = sub.add_parser("history")
    h.add_argument("folder", type=Path)
    h.add_argument("output", type=Path)
    r = sub.add_parser("replay")
    r.add_argument("input", type=Path)
    r.add_argument("output", type=Path)
    args = parser.parse_args()
    dict(extract=extract, plot=plot, history=history, replay=replay)[args.command](args)


if __name__ == "__main__":
    main()
