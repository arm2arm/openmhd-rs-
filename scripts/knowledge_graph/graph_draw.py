"""Draw the radial knowledge graph on a matplotlib axes (static figure and animation frames)."""
import math

import matplotlib.patheffects as pe
from matplotlib.patches import Circle, Wedge

from viz_common import AREA_LIGHT, AREA_ORDER, AREA_SHORT, R_IN, R_NAMED, node_diam

CODE_R = 0.128


def draw_graph(ax, data, pos, sectors, S, smax, theme, areas=AREA_LIGHT, visible=None, alpha=None,
               strength=None, code_label=None, label_scale=1.0, show_named_labels=True, bold_top=8,
               sector_labels=True, wedge_alpha=0.07, highlight=None, primary_note=None, sector_r=1.15):
    works = {w["id"]: w for w in data["works"]}
    final = data["final"]
    strength = strength or S
    visible = set(works) if visible is None else set(visible)
    alpha = alpha or {}
    ink, ink2, surf = theme["ink"], theme["ink2"], theme["surface"]
    halo = [pe.withStroke(linewidth=2.6, foreground=surf)]

    # sector wedges
    for area in AREA_ORDER:
        sc = sectors[area]
        w = Wedge((0, 0), 1.075, math.degrees(sc["a1"]) + 0.6, math.degrees(sc["a0"]) - 0.6, width=1.075 - 0.235,
                  facecolor=areas[area], alpha=wedge_alpha, edgecolor="none", zorder=0)
        ax.add_patch(w)

    top_cited = sorted([k for k in works if works[k]["kind"] != "named"], key=lambda k: -S[k])[:bold_top]

    # edges
    for wid, w in works.items():
        if wid not in visible or wid == "P26":
            continue
        p = pos[wid]
        a = alpha.get(wid, 1.0)
        x0, y0 = CODE_R * math.cos(p["a"]), CODE_R * math.sin(p["a"])
        s = strength.get(wid, 0)
        if w["kind"] == "named":
            lw, al = 0.7, 0.22
        else:
            norm = math.log1p(s) / math.log1p(smax)
            lw, al = 0.5 + 3.0 * norm, 0.30 + 0.35 * norm
        ax.plot([x0, p["x"]], [y0, p["y"]], color=areas[w["area"]], lw=lw, alpha=al * a,
                solid_capstyle="round", zorder=1)
    if "P26" in visible:
        p = pos["P26"]
        ax.plot([0, 0], [CODE_R, p["r"] - 0.03], color=ink, lw=4.2, alpha=alpha.get("P26", 1.0),
                solid_capstyle="round", zorder=2)

    # nodes
    for wid, w in works.items():
        if wid not in visible or wid == "P26":
            continue
        p = pos[wid]
        a = alpha.get(wid, 1.0)
        s = strength.get(wid, 0)
        d = node_diam(max(s, 1), smax, w["kind"])
        col = areas[w["area"]]
        if w["kind"] == "named":
            ax.scatter([p["x"]], [p["y"]], s=d ** 2, facecolor=surf, edgecolor=col, linewidths=2.0, alpha=a, zorder=4)
        else:
            if final[wid]["by_type"].get("rust", 0) > 0:
                ax.scatter([p["x"]], [p["y"]], s=(d + 6.5) ** 2, facecolor="none", edgecolor=ink, linewidths=1.2,
                           alpha=a, zorder=3)
            ax.scatter([p["x"]], [p["y"]], s=d ** 2, facecolor=col, edgecolor=surf, linewidths=2.0, alpha=a, zorder=4)
        if highlight and wid in highlight:
            ax.scatter([p["x"]], [p["y"]], s=(d + 7) ** 2, facecolor="none", edgecolor=col, linewidths=1.4,
                       alpha=0.85, zorder=3)
        # radial label
        if w["kind"] == "named" and not show_named_labels:
            continue
        ang = math.degrees(p["a"])
        right = math.cos(p["a"]) >= -1e-9
        rot = ang if right else ang + 180
        off = d / 2 + (6.5 if (w["kind"] != "named" and final[wid]["by_type"].get("rust", 0) > 0) else 3.5)
        ox, oy = off * math.cos(p["a"]), off * math.sin(p["a"])
        weight = "bold" if wid in top_cited else "normal"
        color = ink2 if w["kind"] == "named" else ink
        style = "italic" if w["kind"] == "named" else "normal"
        # Leave room between adjacent labels in the high-density sectors.
        # The guide preserves the strength-dependent position of the node.
        label_r = max(p["r"], 0.79)
        anchor = label_r * math.cos(p["a"]), label_r * math.sin(p["a"])
        if label_r > p["r"]:
            ax.plot([p["x"], anchor[0]], [p["y"], anchor[1]], color=col, lw=.65,
                    alpha=.55 * a, zorder=2)
            offset = 3.5 + max(0, off - (label_r - p["r"]) * ax.get_position().width
                               * ax.figure.get_figwidth() * 72 / abs(ax.get_xlim()[1] - ax.get_xlim()[0]))
            ox, oy = offset * math.cos(p["a"]), offset * math.sin(p["a"])
        ax.annotate(w["label"], anchor, xytext=(ox, oy), textcoords="offset points",
                    rotation=rot, rotation_mode="anchor", ha="left" if right else "right", va="center",
                    fontsize=7.9 * label_scale, color=color, fontweight=weight, fontstyle=style,
                    path_effects=halo, alpha=a, zorder=6)

    # primary method node
    if "P26" in visible:
        p = pos["P26"]
        a = alpha.get("P26", 1.0)
        ax.add_patch(Circle((p["x"], p["y"]), 0.036, facecolor=surf, edgecolor=ink, lw=2.6, alpha=a, zorder=7))
        ax.add_patch(Circle((p["x"], p["y"]), 0.018, facecolor=ink, edgecolor="none", alpha=a, zorder=8))
        nf = final["P26"]["n_files"]
        ax.text(p["x"], p["y"] + 0.094, "Springel, Mayer & Pakmor 2026", ha="center", va="bottom",
                fontsize=10.0 * label_scale, fontweight="bold", color=ink, path_effects=halo, alpha=a, zorder=9)
        ax.text(p["x"], p["y"] + 0.050, primary_note or f"the method being implemented \u00b7 cited in {nf} files",
                ha="center", va="bottom", fontsize=7.8 * label_scale, color=ink2, path_effects=halo, alpha=a, zorder=9)

    # code node
    ax.add_patch(Circle((0, 0), CODE_R, facecolor=ink, edgecolor=surf, lw=2.5, zorder=10))
    ax.text(0, 0.018 if code_label else 0, "OpenMHD-RS", ha="center", va="center", fontsize=10.0 * label_scale,
            fontweight="bold", color=surf, zorder=11)
    if code_label:
        ax.text(0, -0.036, code_label, ha="center", va="center", fontsize=7.0 * label_scale, color=surf, zorder=11,
                linespacing=1.15)

    # sector labels (direct labels; the figure legend repeats them)
    if sector_labels:
        for area in AREA_ORDER:
            sc = sectors[area]
            m = sc["mid"]
            # Leave the top and bottom margins clear. The four side labels
            # need more space for the names of the newly catalogued works.
            radius = 1.36 if area in ("fv", "grav", "ism", "bench") else sector_r
            x, y = radius * math.cos(m), radius * math.sin(m)
            if area == "std":
                x -= 0.13
            c, s_ = math.cos(m), math.sin(m)
            ha = "center" if abs(c) < 0.3 else ("left" if c > 0 else "right")
            va = "center" if abs(c) >= 0.3 else ("bottom" if s_ > 0 else "top")
            ax.text(x, y, AREA_SHORT[area], ha=ha, va=va, fontsize=9.2 * label_scale, fontweight="bold",
                    color=ink, linespacing=1.15, zorder=6, path_effects=halo)
            dot = (x - 0.035, y) if ha == "left" else (x + 0.035, y) if ha == "right" else (x, y + (0.035 if va == "top" else -0.035))
            ax.scatter([dot[0]], [dot[1]], s=64, color=areas[area], edgecolor=surf, linewidths=1.5, zorder=6)
