"""Static knowledge-graph figure (PNG + SVG)."""
import os
import sys

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from graph_draw import draw_graph
from viz_common import AREA_LIGHT, AREA_ORDER, LIGHT, layout, load, setup_fonts

data = load(sys.argv[1])
outdir = sys.argv[2]
os.makedirs(outdir, exist_ok=True)
setup_fonts()
theme = LIGHT
pos, sectors, S, smax = layout(data)
loc = sum(data["final_loc"].values())
n_cited = sum(1 for w in data["works"] if w["kind"] != "named")
n_named = sum(1 for w in data["works"] if w["kind"] == "named")
n_rust = sum(1 for w in data["works"] if w["kind"] != "named" and w["id"] != "P26" and data["final"][w["id"]]["by_type"].get("rust", 0) > 0)

W, H = 13.5, 12.85
fig = plt.figure(figsize=(W, H), dpi=160, facecolor=theme["surface"])
ax_box = [0.0, 0.128, 1.0, 0.775]
ax = fig.add_axes(ax_box)
ax.set_facecolor(theme["surface"])
xr = 1.70
yh = 2 * xr * (ax_box[3] * H) / (ax_box[2] * W)
ax.set_xlim(-xr, xr)
ax.set_ylim(1.17 - yh, 1.17)
ax.set_aspect("equal")
ax.axis("off")
draw_graph(ax, data, pos, sectors, S, smax, theme, code_label=f"{round(loc / 1000)}k lines of Rust")

fig.text(0.035, 0.976, "What OpenMHD-RS is built on", fontsize=20, fontweight="bold", color=theme["ink"], va="top")
fig.text(0.035, 0.951,
         f"{n_cited} works the repository cites, plus {n_named} classic methods its code names without a citation. "
         "Closer to the centre and larger means referenced by more files.",
         fontsize=10.8, color=theme["ink2"], va="top")
fig.text(0.035, 0.931,
         f"Development snapshot {data['snapshot'][:7]} ({data['snapshot_time'][:10]}) · {data['n_commits_main']} commits since 3 Nov 2026",
         fontsize=9.3, color=theme["ink2"], va="top")

grey = "#9a9a9a"
items = [
    (Line2D([], [], marker="o", ls="", markersize=9, markerfacecolor=grey, markeredgecolor=theme["surface"], markeredgewidth=1.5),
     "Cited work (colour = research area)"),
    (Line2D([], [], marker="o", ls="", markersize=12.5, markerfacecolor=grey, markeredgecolor=theme["ink"], markeredgewidth=1.2),
     f"Also cited inside Rust source ({n_rust} works)"),
    (Line2D([], [], marker="o", ls="", markersize=9, markerfacecolor=theme["surface"], markeredgecolor=grey, markeredgewidth=2),
     "Named in code, not cited (canonical origin for context)"),
]
leg1 = fig.legend([h for h, _ in items], [t for _, t in items], loc="lower left", bbox_to_anchor=(0.03, 0.036),
                  frameon=False, fontsize=9, labelcolor=theme["ink"], handletextpad=0.6, borderaxespad=0,
                  title="Nodes", title_fontsize=9.5, alignment="left", labelspacing=0.7)
leg1.get_title().set_color(theme["ink2"])
area_names = dict(data["areas"])
handles = [Line2D([], [], marker="o", ls="", markersize=9, markerfacecolor=AREA_LIGHT[a], markeredgecolor=theme["surface"])
           for a in AREA_ORDER]
labels = [f"{area_names[a]} ({sectors[a]['n']})" for a in AREA_ORDER]
leg2 = fig.legend(handles, labels, loc="lower left", bbox_to_anchor=(0.43, 0.036), frameon=False, fontsize=9,
                  labelcolor=theme["ink"], ncol=2, columnspacing=1.6, handletextpad=0.5, borderaxespad=0,
                  title="Research areas (number of works)", title_fontsize=9.5, alignment="left", labelspacing=0.7)
leg2.get_title().set_color(theme["ink2"])

fig.text(0.035, 0.011,
         "Strength = number of repository files citing the work, with Rust source ×3, primary-source records ×2 and docs, scripts "
         "and configs ×1. Frozen evidence copies and third-party licence texts are excluded.",
         fontsize=7.8, color=theme["ink2"], ha="left", va="bottom")

fig.savefig(os.path.join(outdir, "knowledge_graph.png"), facecolor=theme["surface"])
if os.environ.get("KG_SVG"):
    fig.savefig(os.path.join(outdir, "knowledge_graph.svg"), facecolor=theme["surface"])
print("ok", n_cited, n_named, n_rust)
