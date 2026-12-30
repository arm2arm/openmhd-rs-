"""Show frozen, total and projected errors of two temporal quadratures."""
import argparse
from pathlib import Path
from statistics import mean

from crossing_time import METHODS, ORACLE, RULES, pick, verify
from plot import BLUE, GREY, GRID, INK, RUST, TEAL, VIOLET, Patch, plt

COLORS = (BLUE, VIOLET, TEAL, RUST)
HEADINGS = ("Fixed cells", "Full integration", "Endpoint projection")


def figure(data):
    fig, axes = plt.subplots(2, 3, figsize=(13.2, 9.5), sharey=True)
    fig.subplots_adjust(left=.085, right=.965, top=.775, bottom=.145, wspace=.14, hspace=.36)
    fig.text(.05, .94, "Splitting the gas step at predicted shock crossings", size=20, weight="bold")
    fig.text(.05, .898, "Quiet mesh   •   128 central labels at two shock spacings   •   whiskers span three tiles",
             size=11.8, color=GREY)
    names = ("Unchanged", "Whole step", "Split at crossings", "Exact time removal")
    fig.legend(handles=[Patch(color=c, label=s) for c, s in zip(COLORS, names)],
               loc="upper left", ncol=4, bbox_to_anchor=(.04, .878), frameon=False)
    for i, method in enumerate(METHODS):
        for j, panel in enumerate(axes[i]):
            panel.spines[:].set_visible(False)
            panel.set_axisbelow(True)
            panel.grid(axis="y", color=GRID)
            panel.tick_params(length=0, pad=5)
            panel.axhline(0, color=GREY, lw=.9)
            panel.set_title(method.title()+"   /   "+HEADINGS[j], loc="left", size=12, weight="bold", pad=10)
            fields = ("density", "pressure")
            rules = (*RULES, ORACLE)
            if j == 2:
                rows = pick(data["endpoints"], method=method, group="central")
                fields = (*fields, "entropy")
                rules = RULES
            else:
                rows = pick(data["terms"], method=method, target=("frozen", "integration")[j])
            panel.set_xticks(range(len(fields)), [k.title() if k != "entropy" else "Log entropy" for k in fields])
            for k, rule in enumerate(rules):
                sample = pick(rows, rule=rule)
                if any(q.get("invalid", 0) for q in sample):
                    continue
                for pos, key in enumerate(fields):
                    values = [q[key+"_mae"] for q in sample]
                    width = .80 / len(rules)
                    x = pos + (k-(len(rules)-1)*.5)*width
                    panel.bar(x, mean(values), width=width*.92, color=COLORS[k])
                    panel.plot([x, x], [min(values), max(values)], color=INK, marker="_", lw=1.2)
            if j == 0:
                panel.set_ylabel("Mean absolute error", color=GREY)
    fig.text(.05, .069, "Density and pressure use fractional errors. Exact removal applies only to the reference time term and gives zero on fixed cells.",
             color=GREY)
    fig.text(.05, .04, "The endpoint projection adds a single cumulative flux change to each archived cell. The trajectory and mesh stay fixed.",
             color=GREY)
    return fig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory
    folder.mkdir(exist_ok=True, parents=True)
    figure(verify()).savefig(folder/"timing.png", dpi=165)
