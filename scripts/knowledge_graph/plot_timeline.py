"""Development-timeline figure: milestones, code growth, commits, implementation map, literature intake."""
import collections
import datetime as dt
import math
import os
import sys

import matplotlib.dates as mdates
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch

from viz_common import loc_ticks
from viz_common import (AREA_LIGHT, AREA_ORDER, CODE_AREA, CODE_ORDER, LIGHT, TZ, code_series, events, load, parse_t,
                        setup_fonts, time_range)

data = load(sys.argv[1])
outdir = sys.argv[2]
os.makedirs(outdir, exist_ok=True)
setup_fonts()
th = LIGHT
INK, INK2, GRID, AXIS, SURF = th["ink"], th["ink2"], th["grid"], th["axis"], th["surface"]
halo = [pe.withStroke(linewidth=2.6, foreground=SURF)]
EVENT_GREY = "#d9d9d9"


def T(mo, d, h=0, mi=0):
    return dt.datetime(2026, mo, d, h, mi, tzinfo=TZ)


X0, X1 = time_range(data)
SNAP_T = parse_t(data["snapshot_time"])

# (time, kind, label, level), curated in viz_common.EVENTS
EVENTS = [(e["time"], e["kind"], e["label"], e["level"]) for e in events()]
ACCEPT_AT = {e["key"]: e["time"] for e in events() if e.get("key")}

ROW_COLOR = {"M0": INK, "M1": AREA_LIGHT["fv"], "Infra": AREA_LIGHT["std"], "M2": AREA_LIGHT["geom"],
             "M3": AREA_LIGHT["std"], "M4": AREA_LIGHT["fv"], "M6": INK2, "G": AREA_LIGHT["grav"], "C": INK2}
GROUP_TITLE = {"M0": "M0 · specification", "M1": "M1 · 2.5D reference", "Infra": "Reproducibility",
               "M2": "M2 · 3D moving mesh", "M3": "M3 · parallel", "M4": "M4 · clocks & adaptation", "M6": "M6 · disc physics", "G": "G · gravity & galaxies", "C": "C · cosmology"}
works = {w["id"]: w for w in data["works"]}

W, H = 18.0, 36.8
fig = plt.figure(figsize=(W, H), dpi=140, facecolor=SURF)
L, R = 0.205, 0.672
heights = [("E", 6.4), ("A", 2.7), ("B", 1.1), ("C", 16.85), ("D", 3.0)]
TITLE_IN, GAP_IN, TOP_IN = 0.62, 0.30, 1.25
y = H - TOP_IN
axes = {}
for key, hin in heights:
    y -= TITLE_IN
    axes[key] = fig.add_axes([L, (y - hin) / H, R - L, hin / H])
    y -= hin + GAP_IN
axE, axA, axB, axC, axD = (axes[k] for k in "EABCD")
for ax in axes.values():
    ax.set_xlim(X0, X1)
    ax.set_facecolor(SURF)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(colors=INK2, labelsize=9.5, length=0)
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=4, tz=TZ))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%-d %b", tz=TZ))
    if ax is not axD:
        ax.tick_params(labelbottom=False)
    if ax is not axE:
        for t, kind, _, _ in EVENTS:
            ax.axvline(t, color=AXIS if kind == "accept" else GRID, lw=1.0, zorder=0)


def panel_title(ax, title, sub):
    bb = ax.get_position()
    fig.text(0.03, bb.y1 + 0.40 / H, title, fontsize=13, fontweight="bold", color=INK, va="bottom")
    fig.text(0.03, bb.y1 + 0.13 / H, sub, fontsize=9.6, color=INK2, va="bottom")


def badge(ax, x, y, n, kind, size=230, fs=8.2, transform=None):
    kw = {} if transform is None else dict(transform=transform)
    face = {"accept": INK, "goal": SURF, "event": EVENT_GREY}[kind]
    edge = INK if kind != "event" else "#b5b5b5"
    ax.scatter([x], [y], s=size, facecolor=face, edgecolor=edge, linewidths=1.3, zorder=5, clip_on=False, **kw)
    ax.text(x, y, str(n), ha="center", va="center", fontsize=fs, fontweight="bold",
            color=SURF if kind == "accept" else INK, zorder=6, clip_on=False, **kw)


# ---------------------------------------------------------------- E: milestones strip + key
axE.set_ylim(-0.35, 1.25 + 0.95 * max(e[3] for e in EVENTS))
axE.set_yticks([])
axE.spines["bottom"].set_visible(False)
axE.axhline(0, color=AXIS, lw=1.0)
for i, (t, kind, label, lvl) in enumerate(EVENTS, 1):
    yy = 0.75 + lvl * 0.95
    axE.plot([t, t], [0, yy], color=INK2 if kind == "accept" else AXIS, lw=1.0, zorder=1)
    badge(axE, t, yy, i, kind)
axK = fig.add_axes([R + 0.012, axE.get_position().y0 - 0.1 / H, 1 - R - 0.03, axE.get_position().height + 0.25 / H])
axK.axis("off")
axK.set_xlim(0, 1)
axK.set_ylim(len(EVENTS) - 0.4, -0.6)
for i, (t, kind, label, _) in enumerate(EVENTS, 1):
    row = i - 1
    badge(axK, 0.025, row, i, kind, size=150, fs=7.2)
    axK.text(0.07, row, t.strftime("%-d %b"), ha="left", va="center", fontsize=8.8, color=INK2)
    axK.text(0.19, row, label, ha="left", va="center", fontsize=8.8, color=INK,
             fontweight="bold" if kind == "accept" else "normal")
panel_title(axE, "Milestones", "Numbered in time order: filled = scoped acceptance recorded in the repository, "
            "outlined = owner goal, grey = notable result")

# ---------------------------------------------------------------- A: lines of Rust
series = sorted(data["series"], key=lambda s: s["t"])
ts = [parse_t(s["t"]) for s in series]
vals = np.array([[code_series(s)[c] for s in series] for c in CODE_ORDER], dtype=float)
cum = np.cumsum(vals, axis=0)
ticks = loc_ticks(cum)
zero = np.zeros(len(ts))
for i, c in enumerate(CODE_ORDER):
    lo = cum[i - 1] if i else zero
    col = AREA_LIGHT[CODE_AREA[c]]
    axA.fill_between(ts, lo, cum[i], color=col, alpha=0.28, lw=0, zorder=1, step="post")
    axA.step(ts, cum[i], where="post", color=col, lw=1.8, zorder=2)
ends = [((cum[i - 1][-1] if i else 0) + cum[i][-1]) / 2 for i in range(len(CODE_ORDER))]
# keep end labels at least 3.4k apart (leader-free nudge within the right margin)
lab_y = list(ends)
for i in range(1, len(lab_y)):
    lab_y[i] = max(lab_y[i], lab_y[i - 1] + 3600)
for i, c in enumerate(CODE_ORDER):
    col = AREA_LIGHT[CODE_AREA[c]]
    axA.scatter([X1 + dt.timedelta(hours=8)], [lab_y[i]], s=40, color=col, clip_on=False, zorder=3)
    axA.text(X1 + dt.timedelta(hours=16), lab_y[i], f"{c}  {vals[i][-1] / 1000:.1f}k", va="center", ha="left",
             fontsize=9.4, color=INK, clip_on=False)
total = cum[-1][-1]
axA.set_ylim(0, 1.03 * ticks[-1])
axA.set_yticks(ticks)
axA.set_yticklabels(["0"] + [f"{n // 1000}k" for n in ticks[1:]])
axA.grid(axis="y", color=GRID, lw=0.8)
axA.set_axisbelow(True)
panel_title(axA, "Lines of Rust written",
            f"{total / 1000:.1f}k lines on {SNAP_T:%-d %b} by subsystem. Colours match the research areas.")

# ---------------------------------------------------------------- B: commits per day
days = collections.Counter(dt.datetime.fromtimestamp(c["at"], TZ).date() for c in data["commits"])
for d, n in days.items():
    x = mdates.date2num(dt.datetime(d.year, d.month, d.day, 12, tzinfo=TZ))
    axB.add_patch(FancyBboxPatch((x - 0.31, 0), 0.62, n, boxstyle="square,pad=0", facecolor="#9b9b9b",
                                 edgecolor="none"))
bmax = max(days.values())
axB.set_ylim(0, bmax * 1.28)
axB.set_yticks([0, 50, 100, 150])
axB.grid(axis="y", color=GRID, lw=0.8)
axB.set_axisbelow(True)
for d in sorted(days, key=lambda d: -days[d])[:2]:
    axB.annotate(f"{days[d]}", (dt.datetime(d.year, d.month, d.day, 12, tzinfo=TZ), days[d]), xytext=(0, 3),
                 textcoords="offset points", ha="center", va="bottom", fontsize=9.4, color=INK)
panel_title(axB, "Commits per day", f"{data['n_nonmerge']} authored commits by author date; {data['n_merges']} merges not counted")

# ---------------------------------------------------------------- C: implementation map
comps = data["components"]
rows, group_y = [], {}
yy, last = 0.0, None
for c in comps:
    if c["group"] != last:
        yy += 0.7 if last else 0.0
        group_y[c["group"]] = yy
        yy += 1.05
        last = c["group"]
    rows.append((yy, c))
    yy += 1.0
axC.set_ylim(yy - 0.2, -0.5)
axC.set_yticks([])
axC.spines["bottom"].set_visible(False)
ytr = axC.get_yaxis_transform()
for g, gy in group_y.items():
    axC.text(-0.012, gy + 0.1, GROUP_TITLE[g], transform=ytr, ha="right", va="center", fontsize=10.3,
             fontweight="bold", color=INK)
    axC.plot([0, 1.62], [gy - 0.35, gy - 0.35], transform=ytr, color=GRID, lw=0.8, zorder=0, clip_on=False)


def short(wid):
    return works[wid]["label"].replace(" (Athena++)", "").replace(" (IAU B3)", "").replace(" (lecture notes)", "")


for yy, c in rows:
    col = ROW_COLOR[c["group"]]
    times = [dt.datetime.fromtimestamp(t, TZ) for t in c["times"]]
    status = c["status"]
    hollow = status in ("specification", "planned")
    if times:
        x0 = mdates.date2num(times[0])
        span = max(mdates.date2num(times[-1]) - x0, 0.1)
        axC.add_patch(FancyBboxPatch((x0, yy - 0.19), span, 0.38, boxstyle="round,pad=0,rounding_size=0.05",
                                     facecolor="none" if hollow else col, alpha=1.0 if hollow else 0.15,
                                     edgecolor=col if hollow else "none", lw=1.3, zorder=1))
        h = 0.13 if hollow else 0.27
        for t in times:
            axC.plot([t, t], [yy - h, yy + h], color=col, lw=0.9, alpha=0.9, zorder=2, solid_capstyle="butt")
    if status == "accepted" and c.get("milestone") in ACCEPT_AT:
        axC.scatter([ACCEPT_AT[c["milestone"]]], [yy], marker="*", s=150, color=INK, edgecolor=SURF, linewidths=1.0, zorder=4)
    axC.text(-0.012, yy, c["name"], transform=ytr, ha="right", va="center", fontsize=9.6, color=INK)
    tag = {"accepted": "accepted", "implemented": "implemented", "in progress": "in progress",
           "specification": "specification", "planned": "planned"}[status]
    cited = [w for w, _ in c["cited"] if works[w]["kind"] != "named"]
    named = [w for w, _ in c["cited"] if works[w]["kind"] == "named"]
    pick = cited[:2] if cited else named[:2]
    if len(pick) == 1:
        pick += [w for w in named if w not in pick][:1]
    lit = " · ".join(short(w) for w in pick) if pick else "–"
    axC.text(1.018, yy, tag, transform=ytr, ha="left", va="center", fontsize=9.0, color=INK2, fontstyle="italic")
    axC.text(1.16, yy, lit, transform=ytr, ha="left", va="center", fontsize=9.0, color=INK)
axC.text(1.018, -0.45, "status", transform=ytr, ha="left", va="center", fontsize=9.2, color=INK2, fontweight="bold")
axC.text(1.16, -0.45, "most-cited works in its files", transform=ytr, ha="left", va="center", fontsize=9.2,
         color=INK2, fontweight="bold")
panel_title(axC, "Implementation map",
            "One tick per commit touching the component; band from first to last commit; hollow = specification only; "
            "black star = covered by an accepted milestone")

# ---------------------------------------------------------------- D: literature intake
first = {wid: parse_t(t) for wid, t in data["first_seen"].items()}
rows_d = ["primary"] + AREA_ORDER
names = dict(data["areas"])
smax = max(data["final"][w]["strength"] for w in works if works[w]["kind"] != "named" and w != "P26")
groups = collections.defaultdict(list)
for wid, t in first.items():
    groups[(works[wid]["area"], t)].append(wid)
for (area, t), ids in groups.items():
    r = rows_d.index(area)
    ids.sort(key=lambda w: -data["final"][w]["strength"])
    per_col = 3
    for k, wid in enumerate(ids):
        ci, ri = divmod(k, per_col)
        n_in_col = min(per_col, len(ids) - ci * per_col)
        yoff = (ri - (n_in_col - 1) / 2) * 0.26
        x = t - dt.timedelta(hours=3) + dt.timedelta(hours=7 * ci)
        s = data["final"][wid]["strength"]
        d = 4.8 + 8.5 * math.sqrt(min(s, smax) / smax)
        colr = INK if area == "primary" else AREA_LIGHT[area]
        if works[wid]["kind"] == "named":
            axD.scatter([x], [r + yoff], s=d ** 2, facecolor=SURF, edgecolor=colr, linewidths=1.5, zorder=3)
        else:
            axD.scatter([x], [r + yoff], s=d ** 2, color=colr, edgecolor=SURF, linewidths=1.0, zorder=3)
axD.set_ylim(len(rows_d) - 0.45, -0.55)
axD.set_yticks(range(len(rows_d)))
axD.set_yticklabels(["Primary method"] + [names[a] for a in AREA_ORDER], fontsize=9.6, color=INK)
axD.tick_params(axis="y", pad=8)
for i in range(len(rows_d)):
    axD.axhline(i, color=GRID, lw=0.6, zorder=0)
cut = T(11, 22, 0)
n_before = sum(1 for t in first.values() if t < cut)
n_day = sum(1 for t in first.values() if cut <= t < cut + dt.timedelta(days=1))
after = len(first) - n_before - n_day
axD.text(1.02, 1, f"{n_before} works before 22 November", transform=axD.get_yaxis_transform(),
         fontsize=10, fontweight="bold", color=INK)
axD.text(1.02, 1.65, "Most concern the 2.5D MHD solver.", transform=axD.get_yaxis_transform(),
         fontsize=9.4, color=INK2)
axD.text(1.02, 3.25, f"{n_day} more on 22 November", transform=axD.get_yaxis_transform(),
         fontsize=10, fontweight="bold", color=INK)
axD.text(1.02, 3.9, "The merger goal adds galaxy models, gravity and gas physics.", transform=axD.get_yaxis_transform(),
         fontsize=9.4, color=INK2)
axD.text(1.02, 5.5, f"{after} more since then", transform=axD.get_yaxis_transform(),
         fontsize=10, fontweight="bold", color=INK)
axD.text(1.02, 6.15, "Recent work includes TreePM, cosmology and disc dynamics.", transform=axD.get_yaxis_transform(),
         fontsize=9.4, color=INK2)
panel_title(axD, "When each work entered the project",
            "First appearance in the repository's text; dot size follows the knowledge-graph strength; hollow = named, not cited")

fig.text(0.03, 1 - 0.40 / H, f"How OpenMHD-RS was built, {X0:%-d %B} to {SNAP_T:%-d %B %Y}", fontsize=22, fontweight="bold", color=INK,
         va="top")
fig.text(0.03, 1 - 0.80 / H,
         f"{data['n_commits_main']} commits ({data['n_nonmerge']} authored, {data['n_merges']} merges) · "
         f"{total / 1000:.0f}k lines of Rust · {len(works)} works in the knowledge graph · snapshot {data['snapshot'][:7]}",
         fontsize=11.5, color=INK2, va="top")
fig.text(0.03, 0.25 / H,
         "Commits replayed in topological order with merge resolutions against each parent. "
         "The series uses six-hour author-time steps and the final snapshot tree. Times are Europe/Berlin.",
         fontsize=8.6, color=INK2, va="bottom")
fig.savefig(os.path.join(outdir, "development_timeline.png"), facecolor=SURF)
if os.environ.get("KG_SVG"):
    fig.savefig(os.path.join(outdir, "development_timeline.svg"), facecolor=SURF)
print("ok", n_before, n_day)
