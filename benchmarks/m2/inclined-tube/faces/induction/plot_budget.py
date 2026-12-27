"""Plot measured corrector transfers from the complete 64-step replay."""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from induction import HERE, PROFILES, pinned, require


raw = pinned(HERE/"short.json", "ef42ee7c63c4c99b6c8bed90d019a15bda70d8043d725d83ff4b66b6a4e569f8")
report = json.loads(raw)
require(report["passed"] and report["through"] == 64, "short replay")
names = {"linear": "Limited linear", **{p: p.title() for p in PROFILES if p != "linear"}}
profiles = ["drift", "resolved", "cold", "compact", "screened", "linear"]
rows = [report["cases"][p+"-64"]["history"][0] for p in profiles]
ink, quiet, face, curl, axial = "#142f41", "#456175", "#246398", "#cd5725", "#007667"
plt.rcParams.update({"text.color": ink, "font.size": 10, "axes.labelcolor": quiet,
                     "xtick.color": quiet, "ytick.color": ink})
fig, axes = plt.subplots(1, 2, figsize=(11.9, 5.85), gridspec_kw={"width_ratios": [1.32, 1]})
fig.subplots_adjust(left=.138, right=.965, top=.665, bottom=.202, wspace=.14)
fig.text(.032, .924, "INCLINED TUBE     /     FIXED MESH     /     16 × 16 × 32", fontsize=9.5,
         weight="bold", color=quiet)
fig.text(.032, .844, "Where the inclined tube loses magnetic energy", fontsize=20, weight="bold")
fig.text(.032, .786, "Compact and Screened lose about 2.6% over 64 steps. Their axial fields differ by a factor of 31.5.",
         fontsize=11.2, color=quiet)
a, b = axes
a.set_title("Magnetic energy loss  (% of initial)", loc="left", weight="bold", pad=13, fontsize=11)
b.set_title("Mean absolute axial field  (10⁻³ × initial RMS)", loc="left", weight="bold", pad=13, fontsize=11)
for ax, end in zip(axes, (5.45, 4.18)):
    ax.set_xlim(0, end)
    ax.set_ylim(5.55, -0.55)
    ax.set_xticks(range(int(end)+1))
    ax.set_axisbelow(True)
    ax.grid(which="major", axis="x", color="#dce4e9", linewidth=.8)
    ax.tick_params(length=0, pad=7)
    ax.set_yticks(range(6))
    ax.set_yticklabels([names[p] for p in profiles] if ax is a else [""]*6)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.axhspan(2.5, 4.5, color="#edf5f5", zorder=-3)
for i, row in enumerate(rows):
    x, y = (-100*row["transfer_over_initial"][k] for k in ("face", "closure"))
    z = 1000*row["closed_axial_over_initial_rms"]
    require(min(x, y, z) >= 0 and abs(x+y-100*(1-row["energy_over_initial"])) < 1e-8, "loss")
    a.barh(i, x, height=.42, color=face)
    a.barh(i, y, left=x, height=.42, color=curl)
    a.text(x+y+.083, i, f"{x+y:.3f}%", va="center", fontsize=9.5, weight="bold")
    b.hlines(i, 0, z, color=axial, lw=1.6)
    b.scatter([z], [i], color=axial, s=48, zorder=3)
    b.text(z+.095, i, f"{z:.4f}", va="center", fontsize=9.5, weight="bold")
fig.legend(handles=[Patch(color=face, label="Induction across faces"),
                    Patch(color=curl, label="Recovery from vector potential"),
                    Line2D([], [], color=axial, marker="o", label="Axial field")],
           loc="lower left", bbox_to_anchor=(.126, .071), ncol=3, frameon=False, handlelength=1.5)
fig.text(.032, .035, "OpenMHD-RS   •   t = 1/16   •   Accepted correctors only. Each target starts from the actual old field.",
         color=quiet, fontsize=9)
fig.savefig(HERE/"short.png", dpi=170, facecolor="white")
