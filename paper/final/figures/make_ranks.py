"""Time of one step against the number of processes (version 18). Run from paper/final:
python3 figures/make_ranks.py

Reads rows.tsv of benchmarks/cosmology/gas-box-ranks, benchmarks/galaxy/node-scaling and
benchmarks/discs/node-scaling. Needs NumPy and Matplotlib.
"""

import csv

from make_v6 import AQUA, BLUE, ORANGE, ROOT, SOFT, plt, save

RUNS = [
    ("cosmology/gas-box-ranks", "e7befc3b", BLUE, "o", "Box, $128^3$ gas cells and $128^3$ particles"),
    ("galaxy/node-scaling", "8816c067", ORANGE, "s", "Merger, $10^5$ gas cells, $2.1\\times10^6$ particles"),
    ("discs/node-scaling", "78d5769c", AQUA, "D", "Disc of gas and dust, $5\\times10^5$ cells"),
]


def times(folder, revision):
    """Seconds per step of the runs with one thread per process, by the number of processes."""
    with open(ROOT / "benchmarks" / folder / "rows.tsv", encoding="utf-8") as page:
        rows = [r for r in csv.DictReader(page, delimiter="\t") if r["revision"] == revision]
    assert rows and len({r["digest"] for r in rows}) == 1, folder
    out = {int(r["nodes"]) * int(r["processes_per_node"]): float(r["seconds_per_step"]) for r in rows if r["threads"] == "1"}
    return sorted((p, s) for p, s in out.items() if p <= 256)


figure, panel = plt.subplots(figsize=(5.6, 3.3))
for folder, revision, colour, mark, name in RUNS:
    p, s = zip(*times(folder, revision))
    panel.plot(p, s, color=colour, marker=mark, label=name)
    panel.plot([p[0], 256], [s[0], s[0] * p[0] / 256], color=colour, lw=0.9, ls=":")
panel.axvline(64, color=SOFT, lw=0.7)
panel.text(61, 0.17, "one node", fontsize=8, ha="right", va="center", color=SOFT)
panel.legend(loc="upper right", fontsize=8, framealpha=1, frameon=True, edgecolor="white")
panel.set_xscale("log", base=2)
panel.set_yscale("log")
panel.set_xticks([1, 4, 16, 64, 256], ["1", "4", "16", "64", "256"])
panel.set_yticks([1, 10, 100], ["1", "10", "100"])
panel.minorticks_off()
panel.set_xlabel("MPI processes, one thread each")
panel.set_ylabel("Seconds per step")
save(figure, "v18_ranks.pdf")
