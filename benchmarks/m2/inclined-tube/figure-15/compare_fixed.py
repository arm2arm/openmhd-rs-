"""Compare both fixed-grid time histories with the visible Figure 15 paths."""
import csv
from hashlib import sha256
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

HERE = Path(__file__).resolve().parent
PINS = {
    "figure-15.csv": "28eb05f255719eeb5a49ff3ebf95aa345bd6f344c040c618bd48a9adab2ce17c",
    "readings.csv": "5b57f964b6b3d7b2e8aeb1d3828b919640145ae91304a7b011d20979f41fe328",
    "../crossing/summary.json": "9aa06fa97d5a53af7e50063f40d02d26d3d14b29ec7208bca8383c58e67079b5",
    "../rectangular/full/fixed.json": "cab592e8eafe67e57086dc3b58ea6b50c4f84c32ed59df6d6fc7b28f50c9320c",
}
FIELDS = {"B2": "energy_over_initial", "Bz": "mean_abs_axial_over_initial_rms"}


def source(name):
    raw = (HERE/name).read_bytes()
    if sha256(raw).hexdigest() != PINS[name]:
        raise ValueError(f"changed comparison input {name}")
    return raw.decode("ascii")


def comparison():
    coarse = json.loads(source("../crossing/summary.json"))
    fine = json.loads(source("../rectangular/full/fixed.json"))
    if coarse["failed"] or not fine["case_passed"] or fine["motion"] != "fixed":
        raise ValueError("fixed history failed")
    histories = {16: coarse["cases"]["fixed"]["history"], 32: fine["cases"]["fixed-32"]["history"]}
    paths = list(csv.DictReader(source("figure-15.csv").splitlines()))
    rows = []
    for r in csv.DictReader(source("readings.csv").splitlines()):
        if r["mesh"] != "fixed" or r["N"] not in ("16", "32"):
            continue
        n, t, panel = int(r["N"]), float(r["t"]), r["panel"]
        sample, = [v for v in histories[n] if v["time"] == t]
        value = sample[FIELDS[panel]]
        lo, estimate, hi = (float(r[k]) for k in ("lower_stroke", "estimate", "upper_stroke"))
        if not lo <= estimate <= hi:
            raise ValueError("invalid stroke")
        rows.append(dict(N=n, mesh="fixed", time=t, quantity=FIELDS[panel], openmhd_rs=value,
                         figure15_estimate=estimate, difference=value-estimate,
                         lower_stroke=lo, upper_stroke=hi, inside_stroke=lo <= value <= hi))
    expected = {(n, name, t) for n in (16, 32) for name in FIELDS.values()
                for t in (1/16, 1/4, 1/2, 3/4, 1)
                if n != 16 or name != FIELDS["B2"] or t <= 1/2}
    if len(rows) != len(expected) or {(r["N"], r["quantity"], r["time"]) for r in rows} != expected:
        raise ValueError("missing or duplicate comparison")
    with (HERE/"fixed-comparison.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return histories, paths, rows


def plot(histories, paths, rows):
    ink, quiet, paper, rust = "#142e43", "#425d6e", "#2665a2", "#b24108"
    plt.rcParams.update({"font.size": 10, "text.color": ink, "axes.labelcolor": quiet,
                         "xtick.color": quiet, "ytick.color": quiet, "pdf.fonttype": 42})
    fig, axes = plt.subplots(2, 2, figsize=(12.5, 8.3))
    fig.subplots_adjust(left=.133, right=.921, top=.761, bottom=.197, wspace=.34, hspace=.31)
    fig.text(.046, .944, "OPENMHD-RS     /     3D FLUX TUBE     /     FIXED GRID", color=quiet,
             fontsize=10, weight="bold")
    fig.text(.046, .879, "One crossing of the inclined magnetic tube", weight="bold", fontsize=22)
    outside = sum(not r["inside_stroke"] for r in rows)
    fig.text(.046, .832, f"{outside} of {len(rows)} matched readings fall outside the printed line widths.",
             color=quiet, fontsize=11.6)
    fig.legend(handles=[Line2D([], [], lw=2.3, color=paper, label="Figure 15"),
                        Line2D([], [], lw=1.6, marker="o", markersize=5, color=rust,
                               label="OpenMHD-RS")],
               loc="center right", bbox_to_anchor=(.962, .843), frameon=False, ncol=2, fontsize=11)
    for col, title in enumerate(("Magnetic energy retained", "Mean absolute axial field / initial RMS")):
        axes[0, col].set_title(title, fontsize=12.5, loc="left", weight="bold", pad=12)
    for i, n in enumerate((16, 32)):
        fig.text(.035, (.644, .326)[i], f"N = {n}", weight="bold", fontsize=12, ha="left")
        for j, (panel, field) in enumerate(FIELDS.items()):
            ax = axes[i, j]
            curve = [p for p in paths if p["N"] == str(n) and p["mesh"] == "fixed" and p["panel"] == panel]
            frames = [f for f in histories[n] if j == 0 or f[field] > 0]
            x = [float(p["t"]) for p in curve]
            y = [float(p["ratio"]) for p in curve]
            ax.set_xlim(0, 1.01)
            ax.set_xticks([0, .25, .5, .75, 1])
            ax.xaxis.set_major_formatter(FuncFormatter(lambda u, _: f"{u:g}"))
            ax.grid(color="#dde5ea", lw=.8)
            ax.tick_params(length=0, pad=6)
            for edge in ax.spines.values():
                edge.set_visible(False)
            if j:
                ax.set_yscale("log")
                ax.set_ylim(.00019, .0086)
                ax.yaxis.set_major_locator(FixedLocator([.0002, .0005, .001, .002, .005]))
                ax.yaxis.set_minor_locator(NullLocator())
                ax.yaxis.set_major_formatter(FuncFormatter(lambda u, _: f"{u:.4f}".rstrip("0")))
            else:
                ax.set_ylim(.822, 1.016)
                ax.set_yticks([.85, .90, .95, 1.])
                ax.yaxis.set_major_formatter(FuncFormatter(lambda u, _: f"{u:.0%}"))
            ax.plot(x, y, color=paper, lw=2.2, solid_capstyle="round")
            ax.plot([f["time"] for f in frames], [f[field] for f in frames], color=rust,
                    lw=1.6, marker="o", ms=5, mec="white", mew=.7)
            label = (lambda v: f"{v:.6f}") if j else (lambda v: f"{v:.2%}")
            for value, color in [(frames[-1][field], rust), (y[-1], paper)]:
                if color == paper and x[-1] < .99:
                    ax.annotate("Curve exits the panel", (x[-1], value), xytext=(7, 7),
                                textcoords="offset points", color=paper, fontsize=9)
                else:
                    ax.annotate(label(value), (1, value), xytext=(8, 0), va="center",
                                textcoords="offset points", color=color, fontsize=9.7, weight="bold")
            if i:
                ax.set_xlabel("Time in box crossings", labelpad=8)
    fig.text(.046, .094, "Each energy curve uses its own initial field. The axial panels have a logarithmic scale. "
             "Markers show saved simulation states.", color=quiet, fontsize=10)
    fig.text(.046, .051, "Published curves adapted from Springel, Mayer & Pakmor (2026), "
             "arXiv:2609.35989v1, Fig. 15, p. 27  ·  CC BY 4.0", color=quiet, fontsize=9.5)
    fig.savefig(HERE/"fixed-comparison.png", dpi=170, facecolor="white")
    fig.savefig(HERE/"fixed-comparison.pdf", metadata={"CreationDate": None}, facecolor="white")


if __name__ == "__main__":
    plot(*comparison())
