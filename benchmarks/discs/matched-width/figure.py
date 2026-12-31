"""Plot measured mass moments and signed work in the matched intervals."""
import gzip
import json
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
pictures = json.loads(gzip.decompress((HERE/"pictures.json.gz").read_bytes()))
energy = json.loads((HERE/"exterior.json").read_text())
tail = next(r for r in json.loads((HERE/"tails.json").read_text())["dust"] if r["cut"] == 0.5)
ink = "#192f40"
mpl.rcParams.update({"axes.spines.right": False, "axes.spines.top": False, "axes.spines.left": False,
                     "axes.edgecolor": "#abb9c4", "text.color": ink, "axes.labelcolor": ink,
                     "xtick.color": ink, "ytick.color": ink, "ytick.major.size": 0, "font.size": 10})
fig, (a, b) = plt.subplots(1, 2, figsize=(10.8, 4.3))
fig.subplots_adjust(left=0.07, bottom=0.19, right=0.97, top=0.76, wspace=0.23)
for ax in (a, b):
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#e5ebef")

a.axvspan(0.5, 3, color="#f0f5f8", zorder=-1)
a.set(xlim=(0, 3), ylim=(0, 0.019), xlabel="Distance from midplane  |z| / H₀")
b.set(xlim=(50, 100), ylim=(0, 8), xlabel="Time  Ωt    ·    ten-unit intervals")
a.set_title("Dust second moment per bin  (H₀²)", loc="left", fontweight="bold", pad=12)
b.set_title("Work and residual  (% of cooling)", loc="left", fontweight="bold", pad=12)
for i, (n, color) in enumerate([("D", "#265e8a"), ("W", "#bb4a15")]):
    fig.text(0.07+0.20*i, 0.91, f"{n}   /   width {20*(i+1)} H₀", color=color, fontweight="bold", fontsize=12)
    dust = np.sum([np.asarray(row["layers"])[:, 1] for row in pictures[n]], axis=0)
    z = (np.arange(30)+0.5)/10
    contribution = (dust[30:]+dust[29::-1])/dust.sum()*z**2
    a.stairs(contribution, np.arange(31)/10, color=color, linewidth=2)
    spans = [energy[n][f"{t}-{t+10}"] for t in range(50, 100, 10)]
    for key, sub, style, marker in [("residual", "trap_0.1", "-", "o"), ("exterior", "5", "--", "^")]:
        b.plot(np.arange(55, 100, 10), [r[key][sub]*100 for r in spans], color=color,
               linestyle=style, marker=marker, linewidth=2)
a.text(0.72, 0.015, f'{tail["share"]:.1%} of added moment\nbeyond 0.5 H₀', fontsize=11, linespacing=1.5)
fig.text(0.54, 0.91, "●  Residual    /    ▲  Exterior estimate, λ ≥ 5 H₀", fontsize=11)
fig.savefig(HERE/"width.png", dpi=150)
