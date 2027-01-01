"""Summarize the registered ID comparison. No extra selection or fitting."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

from cosmic_groups import require


def totals(record):
    a, b = record["cuts"]
    pairs = record["pairs"]
    matrix = record["selection_matrix"]
    shared = record["matched_children"]
    massive = matrix[1][1]
    require(sum(sum(row) for row in matrix) == 64**3, "missing children")
    left = sum(matrix[1])
    right = matrix[0][1]+massive
    all_c = [pair["coarse_count"] for pair in pairs] + [n for _, n in record["unmatched_coarse"]]
    all_f = [pair["fine_count"] for pair in pairs] + [n for _, n in record["unmatched_fine"]]
    require(left == 8*sum(all_c) and right == sum(all_f)
            and all(n >= a for n in all_c) and all(n >= b for n in all_f), "inventory")
    for p in pairs:
        require(p["shared_children"]+p["missing_children"] == 8*p["coarse_count"]
                and p["shared_children"]+p["interlopers"] == p["fine_count"]
                and p["interlopers"] == p["interlopers_from_selected"]+
                p["interlopers_from_below_cut"] and p["reciprocal_majority"], "partition")
    require(shared == sum(p["shared_children"] for p in pairs), "shared")
    result = dict(eligible=record["eligible"], matched=len(pairs), shared=shared,
                  coarse_children=left, fine=right, outside_pair_in_eligible=massive-shared,
                  children_in_small_fine_groups=matrix[1][0], fine_from_small_parents=matrix[0][1],
                  shared_fraction=[shared/left, shared/right] if left and right else None)
    if pairs:
        for field in ("deficit", "interloper_fraction"):
            values = [p[field] for p in pairs]
            result[field] = dict(min=min(values), median=median(values), max=max(values))
        result["interlopers"] = sum(p["interlopers"] for p in pairs)
        result["from_below_cut"] = sum(p["interlopers_from_below_cut"] for p in pairs)
    return result


def view(records):
    ink, text, grey = "#153149", "#425d72", "#d9e3ea"
    colors = ["#14758a", "#eba150", "#c5d5e0"]
    plt.rcParams.update({"text.color": ink, "axes.labelcolor": text, "xtick.color": text,
                         "ytick.color": text, "axes.edgecolor": grey, "font.size": 11,
                         "font.family": "DejaVu Sans"})
    fig = plt.figure(figsize=(14, 6), dpi=144, facecolor="white")
    fig.text(.055, .910, "How much dark matter stays in the same group?", fontsize=22, weight="bold")
    fig.text(.055, .848, "AREPO reference boxes at z = 0    /    Group membership by initial particle ID",
             fontsize=13, color=text)
    ax = fig.add_axes([.09, .24, .38, .49])
    ax.set_title("All groups above the shared mass cut", pad=13, weight="bold", fontsize=13)
    labels = []
    for i, cut in enumerate(("64", "100")):
        m = totals(records[cut]["nominal"])
        for j, denom in enumerate((m["coarse_children"], m["fine"])):
            at = 3.6-i*2.35-j
            labels.append((at, f"{'32³' if j == 0 else '64³'}   ≥{int(cut)*(8 if j else 1)}"))
            left = 0.
            for k, amount in enumerate((m["shared"], m["outside_pair_in_eligible"],
                                        m["children_in_small_fine_groups"] if not j else
                                        m["fine_from_small_parents"])):
                ax.barh(at, amount/denom, left=left, height=.76, color=colors[k])
                if k == 0:
                    ax.text(.03, at, f"{amount/denom:.1%}", color="white", weight="bold", va="center")
                left += amount/denom
    ax.set_yticks(*zip(*labels))
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    ax.spines[["top", "left", "right"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("Share of the selected dark mass on each grid")
    ax.legend(["Matched partner", "Other eligible group", "Below cut"], loc="upper center",
              bbox_to_anchor=(.5, -.245), ncol=3, fontsize=10, frameon=False, handlelength=1.2)
    ax = fig.add_axes([.595, .24, .355, .49])
    pairs = records["64"]["nominal"]["pairs"]
    ax.set_title(f"{len(pairs)} matched pairs at the 64 / 512 cut", pad=13, weight="bold", fontsize=13)
    ax.set_axisbelow(True)
    ax.grid(color=grey, alpha=.7)
    ax.scatter([m["deficit"] for m in pairs], [m["interloper_fraction"] for m in pairs],
               s=56, c=colors[0], edgecolor="white", linewidth=.7, alpha=.92)
    ax.set(xlim=(0, .5), ylim=(0, .5), xlabel="Coarse children outside the fine group",
           ylabel="Fine members from other parents")
    for axis in (ax.xaxis, ax.yaxis):
        axis.set_major_formatter(PercentFormatter(1))
    fig.text(.595, .07, "Each dot represents one pair with a majority in both directions.",
             color=text, fontsize=10)
    path = Path("membership.png")
    fig.savefig(path)
    return sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    data = json.loads(Path("joined.json").read_bytes())
    summary = {}
    for epoch in ("004", "011"):
        summary[epoch] = {key: totals(case["nominal"])
                          for key, case in data[epoch]["mass_cuts"].items()}
    target = data["004"]["source_location"]
    summary["source_shared_fraction"] = [1-target["deficit"], 1-target["interloper_fraction"]]
    summary["png"] = view(data["011"]["mass_cuts"])
    summary["matplotlib"] = matplotlib.__version__
    print(json.dumps(summary, indent=2, sort_keys=True))
