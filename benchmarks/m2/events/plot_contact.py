"""Plot the shortest periodic DE contact using both native owner charts."""

import argparse
import gzip
import hashlib
import json
import tarfile
from fractions import Fraction as F
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
from review_contact_path import component, plus, require, word_number

CASE = "p-28-1-012"
BG, INK, MUTED = "#faf9f5", "#193441", "#526672"
BLUE, ORANGE, TEAL = "#355e85", "#bf5e31", "#17766e"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def stages(directory):
    native = json.loads((directory / "index.json").read_bytes())
    comparison = json.loads((directory / "reference.json").read_bytes())

    def member(name, pin, mapping):
        arpath = directory / name
        require(digest(arpath.read_bytes()) == pin, "changed archive")
        target = CASE + ("/stdout.gz" if name == "evidence.tar.gz" else "/review.json")
        with tarfile.open(arpath) as ar:
            data = ar.extractfile(target).read()
        require(digest(data) == mapping[target], "changed plotted member")
        return data

    raw = gzip.decompress(
        member("evidence.tar.gz", native["sha256"], native["members"])
    )
    review = json.loads(
        member("reference.tar.gz", comparison["sha256"], comparison["members"])
    )
    require(
        native["paths"][CASE] == comparison["paths"][CASE]["native"]
        and native["calibration"]["passed"] is True,
        "original pilot agreement",
    )
    return observations(raw, review)


def observations(raw, review):
    require(
        digest(raw) == review["raw_sha256"] and review["passed"] is True,
        "geometry from the independently checked native output",
    )
    rows = iter(raw.decode("ascii").splitlines())
    hdr = next(rows).split()
    require(hdr[:3] == ["CLOCK", "48", "20"], "original clock format")
    a, b, c, d = map(int, hdr[3:])
    endpoints = [F(a + b, 2 * (1 << 48)), F(c + d, 2 * (1 << 48))]
    data = []
    for row in rows:
        f = row.split()
        if f[0] == "NODE":
            node = {"s": F(int(f[1]), 1 << 20), "sites": {}, "cloud": {}, "backend": {}}
            data.append(node)
        elif f[0] == "SITE":
            node["sites"][f[1]] = tuple(map(word_number, f[2:]))
        elif f[0] == "CLOUD":
            owner = f[1]
            pos = node["sites"][owner]
            corners = []
            for _ in range(int(f[2])):
                tag, x, y, z, h = next(rows).split()
                require(tag == "V", "exact vertex")
                denominator = component(h)
                corners.append(
                    plus(pos, tuple(component(u) / denominator for u in (x, y, z)))
                )
            node["cloud"][owner] = corners
        elif f[0] == "METRIC":
            owner = f[1]
            pos = node["sites"][owner]
            corners = []
            for _ in range(int(f[2])):
                fields = next(rows).split()
                require(fields[0] == "P", "native polygon")
                corners.append(plus(pos, tuple(map(word_number, fields[1:]))))
            node["backend"][owner] = (corners, word_number(f[3]) if corners else F(0))
    require(
        len(data) == 7
        and [bool(r["positive"]) for r in review["stages"]]
        == [False, False, True, True, True, False, False]
        and [r["tag"] for r in review["stages"]] == [n["s"] * (1 << 20) for n in data],
        "seven original observations",
    )
    return data, endpoints


def draw(directory, out):
    draw_observations(stages(directory), out)


def draw_observations(sample, out):
    data, (birth, death) = sample
    mid = (birth + death) / 2
    v = data[3]
    owner, peer = sorted(v["backend"])
    reference = v["cloud"][owner]
    require(
        len(reference) == 3 and set(reference) == set(v["cloud"][peer]),
        "two exact opposite incidences",
    )
    center = [sum(p[j] for p in reference) / 3 for j in (0, 1)]

    def xy(poly):
        return tuple([float((p[j] - center[j]) * 10**10) for p in poly] for j in (0, 1))

    plt.rcParams.update(
        {
            "font.size": 10,
            "axes.edgecolor": "#b7c1c0",
            "axes.labelcolor": INK,
            "text.color": INK,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
        }
    )
    fig, ax = plt.subplots(
        1,
        2,
        figsize=(11.3, 5.05),
        gridspec_kw={"width_ratios": [0.86, 1.26]},
        facecolor=BG,
    )
    fig.subplots_adjust(left=0.095, right=0.970, bottom=0.225, top=0.72, wspace=0.32)
    for s in ax:
        s.set_facecolor(BG)
        s.spines[["top", "right"]].set_visible(False)
        s.grid(color="#dfe4df", lw=0.65)
        s.set_axisbelow(True)
        s.tick_params(length=0, pad=5)
    left, right = ax
    x, y = xy(reference + [reference[0]])
    left.fill(x, y, facecolor="#c9e2dc", edgecolor=TEAL, lw=1.8, label="Exact triangle")
    for site, marker, clr, size in [(owner, "o", BLUE, 62), (peer, "+", ORANGE, 42)]:
        x, y = xy(v["backend"][site][0])
        if marker == "o":
            left.scatter(
                x,
                y,
                s=size,
                marker=marker,
                facecolors=BG,
                edgecolors=clr,
                linewidths=1.55,
                zorder=3,
                label="Cell D",
            )
        else:
            left.scatter(
                x,
                y,
                s=size,
                marker=marker,
                color=clr,
                linewidths=1.35,
                zorder=4,
                label="Cell E",
            )
    left.set_aspect("equal", adjustable="datalim")
    left.margins(0.15)
    left.xaxis.set_major_locator(MaxNLocator(5))
    left.yaxis.set_major_locator(MaxNLocator(5))
    left.set_xlabel(r"$x-x_{\rm cent}$  $(10^{-10}L)$")
    left.set_ylabel(r"$y-y_{\rm cent}$  $(10^{-10}L)$")
    left.set_title("Face at the middle sample", loc="left", fontsize=13, pad=12)
    left.legend(
        loc="upper center",
        bbox_to_anchor=(0.50, -0.21),
        frameon=False,
        ncol=3,
        fontsize=8.4,
        handlelength=1.1,
        handletextpad=0.32,
        columnspacing=0.85,
    )
    tx = lambda s: float((s - mid) * 10**6)
    off = tx(death)
    right.axvspan(-off, off, color="#dce9e4", lw=0)
    for s in (birth, death):
        right.axvline(tx(s), color=TEAL, lw=1.1, ls="--")
    for j, n in enumerate(data[1:-1]):
        x = tx(n["s"])
        for k, site in enumerate((owner, peer)):
            value = float(n["backend"][site][1] * 10**20)
            if k == 0:
                right.scatter(
                    x,
                    value,
                    s=72,
                    marker="o",
                    edgecolors=BLUE,
                    facecolors=BG,
                    lw=1.7,
                    zorder=3,
                )
            else:
                right.scatter(
                    x, value, s=40, marker="+", color=ORANGE, lw=1.45, zorder=4
                )
    right.set_xlim(-1.23 * off, 1.23 * off)
    peak = float(v["backend"][owner][1] * 10**20)
    right.set_ylim(-0.1 * peak, 1.30 * peak)
    right.text(-off + 2, peak * 1.13, "birth", color=TEAL, fontsize=9)
    right.text(
        off - 2, peak * 1.13, "disappearance", color=TEAL, fontsize=9, ha="right"
    )
    right.set_xlabel("Time from mid-contact (millionths of the outer step)")
    right.set_ylabel(r"Area  $(10^{-20}L^2)$")
    right.set_title("Area recorded from both cells", loc="left", fontsize=13, pad=12)
    fig.text(
        0.045,
        0.91,
        "A Voronoi face opens and closes inside one timestep",
        fontsize=20,
        weight="bold",
    )
    fig.text(
        0.047,
        0.839,
        f"The contact lasts {float((death - birth) * 100):.4f}% of the step. Both cell views resolve the same three corners.",
        fontsize=10.5,
        color=MUTED,
    )
    fig.text(
        0.047,
        0.035,
        "Periodic unit cube, 69 moving-mesh generators. The face is also absent at the start and end of the outer step.",
        fontsize=9,
        color=MUTED,
    )
    fig.savefig(out, dpi=180, facecolor=BG)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("measurement", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    draw(args.measurement, args.output)
