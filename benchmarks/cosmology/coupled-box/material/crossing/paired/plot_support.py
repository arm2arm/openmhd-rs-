#!/usr/bin/env python3
"""Plot archived flank diagnostics. No solver or fit is run."""
from hashlib import sha256
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import PercentFormatter

HERE = Path(__file__).resolve().parent
INK, SLATE, LINE = "#132b3b", "#455c6a", "#d7e1e6"
BLUE, RUST = "#1f659a", "#b74721"
COLORS = {
    "overlap": ("Overlap", "#087765"),
    "entropy_disjoint": ("Entropy disjoint", "#cd542d"),
    "incompatible_jump": ("Jump incompatible", "#5b5290"),
    "no_separated_flanks": ("Flanks inseparable", "#9bafbf"),
    "no_reference_support": ("No reference interval", "#e7e8ee"),
}


def read(end):
    raw = (HERE/f"through-{end}.json").read_bytes()
    report = json.loads(raw)
    if not report["passed"] or report["through"] != end:
        raise ValueError("unreleased measurement")
    prior = HERE/f"through-{98 if end == 128 else 128}.json"
    reference = (HERE.parent/"refine/widths.json").read_bytes()
    if (report["prior_sha256"] != sha256(prior.read_bytes()).hexdigest()
            or report["native_pins"]["widths"] != sha256(reference).hexdigest()):
        raise ValueError("changed reference")
    def right(rows):
        data = [u for u in rows if u["side"] == "right" and u["step"] <= 2*end]
        if [u["step"] for u in data] != list(range(197, 2*end+1)):
            raise ValueError("incomplete common time samples")
        return data
    new, old = right(report["physical_intervals"]["rows"]), right(json.loads(reference)["rows"])
    for u, v in zip(new, old):
        if any(u[k] != v[k] for k in ("a", "face", "intervals", "step")):
            raise ValueError("changed physical sample")
    return new, old


def main():
    early, _ = read(128)
    new, old = read(192)
    if new[:len(early)] != early:
        raise ValueError("changed earlier interval diagnostics")
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "text.color": INK,
                         "axes.labelcolor": SLATE, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": LINE, "xtick.color": SLATE, "ytick.color": SLATE})
    fig = plt.figure(figsize=(12, 6.35), facecolor="white")
    fig.text(.045, .918, "The jump test depends on where the gas is sampled", size=18, weight="bold")
    fig.text(.045, .862, "128 gas layers   /   Right side   /   Clock 768 sampled at the epochs of clock 384",
             size=11, color=SLATE)
    fig.text(.045, .766, "A    Entropy gap with paired pressure", weight="bold", size=12)
    fig.text(.515, .766, "B    Jump ranges after the fold", weight="bold", size=12)
    left = fig.add_axes([.096, .279, .36, .423])
    right = fig.add_axes([.665, .279, .299, .423])
    left.axhline(0., color="#758794", lw=1.1)
    left.set_axisbelow(True)
    left.grid(axis="y", color=LINE, linewidth=.7)
    for k, color, marker, name in (("768_eos", RUST, "o", "64-layer intervals"),
                                    ("768_native", BLUE, "s", "Native cells")):
        values = [(u["a"], u["samples"][k][1]) for u in early if u["samples"][k][1] is not None]
        if len(values) != len(early):
            raise ValueError("gap unavailable")
        left.scatter(*zip(*values), color=color, s=12, lw=0., marker=marker, label=name)
    left.set_xlim(.3985, .462)
    left.set_ylim(-.21, 1.)
    left.set_xticks([.40, .42, .44, .46])
    left.set_yticks([-.2, 0, .2, .4, .6, .8, 1.])
    left.yaxis.set_major_formatter(PercentFormatter(1., decimals=0))
    left.legend(loc="upper left", frameon=False, handletextpad=.25, markerscale=1.65)
    left.set_xlabel("Scale factor a   ·   first 60 samples", labelpad=9)
    centers = [u["a"] for u in new]
    edges = [.4, *[(a+b)/2 for a, b in zip(centers, centers[1:])], centers[-1]]
    seen = set()
    bands = [(old, "768_native", "Original\nNative cells"), (new, "768_native", "Paired\nNative cells"),
             (old, "768_eos", "Original\n64-layer intervals"), (new, "768_eos", "Paired\n64-layer intervals")]
    for j, (data, key, label) in enumerate(bands):
        verdicts = [row["samples"][key][0] for row in data]
        seen.update(verdicts)
        for i, status in enumerate(verdicts):
            right.axvspan(edges[i], edges[i+1], ymin=1-(j+.83)/4, ymax=1-(j+.17)/4,
                          color=COLORS[status][1], ec="none", antialiased=False)
        right.text(-.05, 1-(j+.5)/4, label, ha="right", va="center", transform=right.transAxes,
                   fontsize=9.6, linespacing=1.35)
    right.set_yticks([])
    right.spines["left"].set_visible(False)
    right.set_xlim(edges[0], edges[-1])
    right.set_xticks([.4, .45, .5, .55, .6, .625], ["0.40", "0.45", "0.50", "0.55", "0.60", ""])
    right.set_xlabel("Scale factor a   ·   all 188 samples", labelpad=9)
    keys = [Patch(color=color, label=label) for k, (label, color) in COLORS.items() if k in seen]
    fig.legend(handles=keys, loc="center", bbox_to_anchor=(.5, .137), frameon=False, ncol=len(keys),
               columnspacing=2., handlelength=1.3, fontsize=9.6)
    fig.text(.045, .047, "A positive gap rules out entropy overlap. The 64-layer intervals follow the coarse solution. "
             "Overlap alone cannot confirm a shock.", color=SLATE, size=9.6)
    fig.savefig(HERE/"support.png", dpi=155, metadata={"Software": "OpenMHD-RS"})
    plt.close(fig)


if __name__ == "__main__":
    main()
