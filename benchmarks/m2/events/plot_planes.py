"""Plot native periodic image choices and the independently checked family totals."""

import argparse
import gzip
import hashlib
import json
import struct
import tarfile
from itertools import product
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter

CASE = "p-9-0-012"
BG, INK, MUTED = "#faf9f5", "#172e39", "#49616d"
KEPT, PRUNED, OWNER = "#b34c24", "#758e99", "#144f58"


def sha(body):
    return hashlib.sha256(body).hexdigest()


def observed_pair(native, originals):
    index = json.loads((native / "index.json").read_bytes())
    for path, pin in (
        (native / "evidence.tar.gz", index["sha256"]),
        (originals / "evidence.tar.gz", index["original_archive"]),
    ):
        if sha(path.read_bytes()) != pin:
            raise ValueError("changed trajectory or native archive")
    with tarfile.open(native / "evidence.tar.gz") as ar:
        compressed = ar.extractfile(CASE + "/stdout.gz").read()
    with tarfile.open(originals / "evidence.tar.gz") as ar:
        literal = ar.extractfile(CASE + "/literal.json").read()
    if (
        sha(compressed) != index["members"][CASE + "/stdout.gz"]
        or sha(literal) != index["input_links"][CASE]["literal_sha256"]
    ):
        raise ValueError("changed original pair")
    p = json.loads(literal)
    owner, other = p["sites"][3:5]

    def number(s):
        return struct.unpack(">d", bytes.fromhex(s))[0]

    widths = tuple(map(number, p["width"]))

    def plotted_site(site, j):
        return (
            number(site["position"][j])
            + widths[j] * site["winding"][j]
            + number(site["velocity"][j]) * number(p["dt"]) / 2
        )

    active = None
    for line in gzip.decompress(compressed).decode("ascii").splitlines():
        f = line.split()
        if f[0] == "OWNER":
            active = f[1]
        elif f[0] == "ROW" and active == owner["id"] and f[1] == other["id"]:
            bounds = list(map(int, f[2:8]))
            tags = f[8]
            copies = list(
                product(*(range(a, b + 1) for a, b in zip(bounds[:3], bounds[3:])))
            )
            if len(tags) != 5 * len(copies):
                raise ValueError("incomplete image range for the D–E pair")
            points = {True: [], False: []}
            for i, image in enumerate(copies):
                selected = int(tags[5 * i : 5 * i + 5], 16) < 0x10000
                if image == (0, 0, 0) and not selected:
                    raise ValueError("original transient face competitor was removed")
                points[selected].append(
                    tuple(
                        (plotted_site(other, j) - plotted_site(owner, j)) / widths[j]
                        + image[j]
                        for j in range(3)
                    )
                )
            return points
    raise ValueError("missing D–E pair")


def draw(native, originals, output):
    raw = (native / "summary.json").read_bytes()
    reduction = json.loads((native / "reduction.json").read_bytes())
    summary = json.loads(raw)
    if (
        summary.get("passed") is not True
        or summary["paths"] != 108
        or summary["permutation_groups"] != 18
        or reduction["terminal"]["status"] != "finished"
        or reduction["receipt"]["uuid"] != reduction["terminal"]["id"]
        or reduction["receipt"]["outputs"]["summary.json"]
        != {"sha256": sha(raw), "bytes": len(raw)}
    ):
        raise ValueError("incomplete joint independent comparison")
    render(native, originals, summary, output)


def render(native, originals, summary, output):
    points = observed_pair(native, originals)
    fig = plt.figure(figsize=(11.4, 5.25), facecolor=BG)
    fig.subplots_adjust(left=0.035, right=0.965, bottom=0.18, top=0.78, wspace=0.18)
    grid = fig.add_gridspec(1, 2, width_ratios=[1.13, 1])
    space = fig.add_subplot(grid[0], projection="3d", facecolor=BG)
    space.set_proj_type("ortho")
    space.set_box_aspect((1, 1, 1))
    space.view_init(elev=17, azim=-54)
    space.grid(False)
    for axis in (space.xaxis, space.yaxis, space.zaxis):
        axis.set_ticks([-2, 0, 2])
        axis.pane.set_visible(False)
        axis.line.set_color("#a1aeb1")
    for x0 in product((-0.5, 0.5), repeat=3):
        for j in range(3):
            if x0[j] < 0:
                x1 = list(x0)
                x1[j] = 0.5
                space.plot(*zip(x0, x1), color=OWNER, lw=1.2, zorder=5)
    for keep, color, size, alpha in ((False, PRUNED, 8, 0.35), (True, KEPT, 25, 0.94)):
        space.scatter(
            *zip(*points[keep]),
            s=size,
            c=color,
            alpha=alpha,
            linewidths=0,
            depthshade=False,
        )
    space.scatter([0], [0], [0], marker="D", s=32, color=OWNER, depthshade=False)
    for axis, label in (
        (space.set_xlabel, "x / L"),
        (space.set_ylabel, "y / L"),
        (space.set_zlabel, "z / L"),
    ):
        axis(label, labelpad=-3, color=MUTED, fontsize=9)
    space.tick_params(pad=-1, colors=MUTED, labelsize=8)
    space.set_title(
        "Images of E, viewed from cell D", loc="left", fontsize=13, color=INK, pad=0
    )
    handles = [
        Line2D([], [], marker=m, linestyle="", color=c, markersize=size, label=l)
        for m, c, size, l in (
            ("D", OWNER, 5, "Owner D"),
            ("o", KEPT, 7, f"Retained ({len(points[True])})"),
            ("o", PRUNED, 5, f"Excluded ({len(points[False])})"),
        )
    ]
    space.legend(
        handles=handles,
        loc="lower center",
        bbox_to_anchor=(0.51, -0.12),
        frameon=False,
        ncol=3,
        fontsize=8,
        handletextpad=0.3,
        columnspacing=1,
    )
    ax = fig.add_subplot(grid[1], facecolor=BG)
    counts = summary["periodic"]
    rows = [
        ("Other sites · excluded", counts["real_pruned"], PRUNED),
        ("Other sites · retained", counts["real_kept"], KEPT),
        ("Own site · excluded", counts["own_strict"], PRUNED),
        ("Own site · edge or corner", counts["own_edge"] + counts["own_vertex"], OWNER),
        ("Own site · axial wall", counts["own_axis"], OWNER),
    ]
    if sum(v for _, v, _ in rows) != counts["images"]:
        raise ValueError("unclosed periodic inventory")
    for j, (label, v, color) in enumerate(rows):
        ax.hlines(j, 1, v, color=color, lw=2.4)
        ax.scatter([v], [j], s=36, c=color, zorder=3)
        ax.annotate(
            f"{v:,}",
            (v, j),
            xytext=(6, 0),
            textcoords="offset points",
            va="center",
            color=INK,
            fontsize=8,
        )
    ax.set_xscale("log")
    ax.set_xlim(1e4, max(v for _, v, _ in rows) * 13)
    ax.set_ylim(len(rows) - 0.45, -0.55)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows], fontsize=9, color=INK)
    ax.set_xticks([1e4, 1e5, 1e6, 1e7, 1e8])
    ax.xaxis.set_major_formatter(
        FuncFormatter(lambda v, _: f"{v / 1e6:g}M" if v >= 1e6 else f"{v / 1e3:g}k")
    )
    ax.minorticks_off()
    ax.grid(axis="x", color="#d9dfdd", lw=0.65)
    ax.set_axisbelow(True)
    ax.spines[["left", "top", "right"]].set_visible(False)
    ax.spines["bottom"].set_color("#a1aeb1")
    ax.tick_params(length=0, pad=4, axis="both")
    ax.tick_params(axis="x", colors=MUTED, labelsize=8)
    ax.set_xlabel(
        "Image-plane decisions across 54 periodic paths", color=MUTED, fontsize=9
    )
    ax.set_title(
        "What survives the geometric test?", loc="left", fontsize=13, color=INK, pad=11
    )
    fig.text(
        0.042,
        0.92,
        "Which neighbours can reach a moving Voronoi cell?",
        fontsize=21,
        fontweight="bold",
        color=INK,
    )
    fig.text(
        0.044,
        0.853,
        "Images are shown at midstep. The geometric test covers the entire trajectory.",
        fontsize=10.5,
        color=MUTED,
    )
    fig.text(
        0.044,
        0.035,
        "Unit periodic cube  ·  69 generators per path  ·  Counts include both owner orientations.",
        fontsize=9,
        color=MUTED,
    )
    fig.savefig(output, dpi=180, facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("native", type=Path)
    p.add_argument("originals", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    draw(a.native, a.originals, a.out)
