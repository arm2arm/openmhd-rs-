"""Show mean wall time per step and individual ABBA repeats from the C03 receipts."""
import argparse
import json
import math
from pathlib import Path

import matplotlib.pyplot as plt


ARCHIVE = Path(__file__).resolve().parents[4] / "tests/reference/m2_c03_recovery"
CASES = ("blast-n64-fixed", "blast-n64-rigid", "vortex-n64-fixed", "vortex-n64-rigid")
COMPARISONS = (
    ("Velocity lookup", "444130898a", "a59ac1cff9", "paired.json"),
    ("On-demand slopes", "a59ac1cff9", "bdeda42e1f", "marginal.json"),
    ("Both changes", "444130898a", "bdeda42e1f", "paired.json"),
)


def load():
    groups = []
    prefixes = {}
    seen = set()
    for title, baseline, optimized, filename in COMPARISONS:
        receipt = json.loads((ARCHIVE / optimized / filename).read_bytes())
        sources = [receipt["builds"][k]["source"][:10] for k in ("before", "after")]
        if sources != [baseline, optimized] or set(receipt["cases"]) != set(CASES):
            raise ValueError(f"{title} needs all four cases on the specified builds")
        for key, case in receipt["cases"].items():
            if prefixes.setdefault(key, case["stage_prefix"]) != case["stage_prefix"] or case["workflow"] in seen:
                raise ValueError(f"{key} needs identical physical stages and independent workflows")
            seen.add(case["workflow"])
            for timing in case["seconds_per_step"].values():
                pair = timing["repeats"]
                if len(pair) != 2 or min(pair) <= 0 or not math.isclose(sum(pair) / 2, timing["total"]):
                    raise ValueError(f"unexpected repeat timings for {key}")
        groups.append((title, [receipt["cases"][k]["seconds_per_step"] for k in CASES]))
    return groups


def draw(path):
    groups = load()
    high = math.ceil(max(max(t["repeats"]) for _, rows in groups for row in rows for t in row.values()))
    ink, muted, before, after = "#102740", "#415672", "#616F87", "#087863"
    fig, axes = plt.subplots(1, 3, figsize=(13, 5.2), facecolor="white")
    fig.subplots_adjust(left=.115, right=.985, bottom=.22, top=.73, wspace=.135)
    fig.text(.028, .925, "REANA   /   Time per 64³ step", color=ink, weight="bold", size=19)
    fig.text(.028, .853, "8 threads   •   2 runs per executable on the same worker   •   Steps 2–16 of each run",
             color=muted, size=11)
    labels = ["Fixed blast", "Rigid blast", "Fixed vortex", "Rigid vortex"]
    for column, (ax, (title, rows)) in enumerate(zip(axes, groups)):
        ax.set_title(title, fontsize=12, weight="bold", loc="left", color=ink, pad=10)
        ax.set_xlim(0, high * 1.28)
        ax.set_xticks(range(0, high + 1, max(1, high // 5)))
        ax.set_xlabel("Seconds per step", color=muted)
        ax.set_ylim(len(rows) - .52, -.53)
        ax.set_yticks(range(len(labels)), labels if column == 0 else [])
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#E1E9F0", lw=.9)
        ax.tick_params(length=0, pad=6, labelcolor=muted)
        ax.set_frame_on(False)
        for k, row in enumerate(rows):
            for name, shift, color in (("before", -.155, before), ("after", .155, after)):
                t = row[name]
                ax.barh(k + shift, t["total"], height=.245, color=color)
                ax.scatter(t["repeats"], [k + shift] * 2, s=22, facecolor="white", edgecolor=color, zorder=5)
            delta = 100 * (row["after"]["total"] / row["before"]["total"] - 1)
            ax.text(high * 1.26, k, f"{delta:+.1f}%", ha="right", va="center",
                    color=after if delta < 0 else "#A0370E", weight="bold")
    fig.text(.116, .065, "■  Before", color=before, weight="bold")
    fig.text(.232, .065, "■  After", color=after, weight="bold")
    fig.text(.33, .065, "○  Individual runs      Negative changes mean less time. Each pair can use a different worker.",
             color=muted)
    fig.savefig(path, dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    draw(parser.parse_args().output)
