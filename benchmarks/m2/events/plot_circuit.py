"""Plot the measured transient contact times and their visibility to uniform timesteps."""

import argparse
import gzip
import hashlib
import json
import tarfile
from collections import Counter
from fractions import Fraction
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

DEN = 1 << 48
LEVELS = range(8, 15)
DEPTHS = (9, 16, 28)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def sample(a, b, level):
    step = DEN >> level
    return (a // step + 1) * step < b


def coverage(native, original):
    summary = (native / "summary.json").read_bytes()
    receipt = json.loads((native / "reduction.json").read_bytes())
    index = json.loads((native / "index.json").read_bytes())
    if (
        digest(summary) != receipt["receipt"]["outputs"]["summary.json"]["sha256"]
        or not json.loads(summary)["passed"]
    ):
        raise ValueError("missing finite-root comparison")
    for file, expected in [
        (native / "evidence.tar.gz", index["sha256"]),
        (original / "evidence.tar.gz", index["original_archive"]),
    ]:
        if digest(file.read_bytes()) != expected:
            raise ValueError("changed original root inputs or outputs")
    hits = Counter()
    totals = Counter()
    shortest = {}
    with (
        tarfile.open(native / "evidence.tar.gz") as ar,
        tarfile.open(original / "evidence.tar.gz") as ref,
    ):
        for k in sorted(index["paths"]):
            p = json.load(ref.extractfile(k + "/literal.json"))
            b = ar.extractfile(k + "/stdout.gz").read()
            if digest(b) != index["members"][k + "/stdout.gz"]:
                raise ValueError("changed native root record")
            pair = [
                tuple(map(int, row.split()[1:3]))
                for row in gzip.decompress(b).splitlines()[1:]
            ]
            (l_lo, l_hi), (r_lo, r_hi) = pair
            depth = p["epsilon_exponent"]
            totals[depth] += 1
            for level in LEVELS:
                yes = sample(l_hi, r_lo, level)
                if yes != sample(l_lo, r_hi, level):
                    raise ValueError(f"ambiguous placement {k}, level {level}")
                hits[depth, level] += yes
            if depth == 28 and p["periodic"] and p["permutation"] == [0, 1, 2]:
                shortest[p["centre_shift_1024"]] = [
                    (a + b) / (2 * DEN) for a, b in pair
                ]
    if totals != Counter({v: 36 for v in DEPTHS}) or set(shortest) != {-1, 0, 1}:
        raise ValueError("expected three depths and three shifts")
    return hits, shortest


def draw(native, original, out):
    hits, short = coverage(native, original)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "svg.fonttype": "none",
        }
    )
    bg = "#fcfaf6"
    ink = "#172e39"
    orange = "#a64d21"
    muted = "#536976"
    line = "#c6d0cf"
    fig, (left, right) = plt.subplots(
        1, 2, figsize=(12.0, 5.0), gridspec_kw={"width_ratios": [1.04, 1.16]}
    )
    fig.patch.set_facecolor(bg)
    for ax in (left, right):
        ax.set_facecolor(bg)
        ax.tick_params(colors=muted, width=0.65)
        ax.spines["left"].set_color(line)
        ax.spines["bottom"].set_color(line)
    fig.subplots_adjust(left=0.095, right=0.97, top=0.71, bottom=0.23, wspace=0.37)
    fig.text(
        0.045,
        0.905,
        "A short-lived face between timestep samples",
        fontsize=22,
        fontweight="bold",
        color=ink,
    )
    fig.text(
        0.046,
        0.83,
        "Exact event brackets from 108 moving-generator paths in bounded and periodic boxes",
        fontsize=11,
        color=muted,
    )
    center = Fraction(1, 3)

    def offset(t):
        return 1000 * (float(t) - float(center))

    levels = tuple(LEVELS)
    for k in range(336, 348):
        x = offset(Fraction(k, 1024))
        if -1.55 < x < 1.55:
            left.axvline(x, color="#66828d", lw=1.15, ls=(0, (3, 3)), zorder=1)
    for i, shift in enumerate((-1, 0, 1)):
        a, b = map(offset, short[shift])
        left.hlines(i, -1.5, 1.5, color="#e1e5e2", lw=1, zorder=0)
        left.plot([a, b], [i, i], lw=8, color=orange, solid_capstyle="butt")
        left.vlines([a, b], i - 0.12, i + 0.12, lw=1.3, color=orange)
    left.set_xlim(-1.55, 1.55)
    left.set_ylim(-0.58, 2.55)
    left.set_yticks(range(3), ["−1/1024", "0", "+1/1024"])
    left.set_xticks([-1.5, -1, -0.5, 0, 0.5, 1, 1.5])
    left.set_xlabel(
        r"Time from $s=1/3$  ($10^{-3}$ of the step)", labelpad=9, color=ink
    )
    left.set_ylabel("Centre shift", labelpad=6, color=ink)
    left.set_title(
        "Narrowest contact",
        loc="left",
        fontsize=14,
        fontweight="bold",
        color=ink,
        pad=10,
    )
    left.legend(
        handles=[
            Patch(facecolor=orange, label="Face present"),
            Line2D([0], [0], color="#66828d", ls="--", label="1,024-interval grid"),
        ],
        loc="upper center",
        bbox_to_anchor=(0.5, -0.32),
        ncol=2,
        frameon=False,
        fontsize=9,
        handlelength=1.5,
    )
    a = [[hits[d, k] for k in levels] for d in DEPTHS]
    cmap = ListedColormap(["#eadcd1", "#a7c9c5", "#1c716d"])
    right.imshow(
        a, cmap=cmap, norm=BoundaryNorm([-0.5, 0.5, 35.5, 36.5], 3), aspect="auto"
    )
    for i, d in enumerate(DEPTHS):
        for j, k in enumerate(levels):
            v = hits[d, k]
            right.text(
                j,
                i,
                str(v),
                ha="center",
                va="center",
                color="white" if v == 36 else ink,
                fontsize=12,
                fontweight="bold",
            )
    right.set_xticks(range(len(levels)), [str(1 << k) for k in levels], fontsize=8.5)
    right.set_yticks(range(3), [rf"$2^{{-{d}}}$" for d in DEPTHS])
    right.set_ylabel(r"Depth $\epsilon$", color=ink)
    right.set_xlabel("Uniform intervals per proposed step", labelpad=9, color=ink)
    right.set_title(
        "Paths with an interior sample  /  36",
        loc="left",
        fontsize=14,
        fontweight="bold",
        color=ink,
        pad=10,
    )
    for j in range(len(levels) - 1):
        right.axvline(j + 0.5, color=bg, lw=1)
    for i in range(2):
        right.axhline(i + 0.5, color=bg, lw=1)
    right.tick_params(length=0, pad=6)
    for spine in right.spines.values():
        spine.set_visible(False)
    fig.text(
        0.535,
        0.065,
        "A sample counts only when it lies strictly between both roots.",
        fontsize=9,
        color=muted,
    )
    fig.savefig(out, dpi=170, facecolor=fig.get_facecolor())
    plt.close(fig)
    return a


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("native", "original", "figure"):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    print(json.dumps(draw(a.native, a.original, a.figure)))
