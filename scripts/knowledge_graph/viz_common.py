"""Shared palette, layout and helpers for the OpenMHD-RS knowledge-graph figures."""
import csv
import datetime as dt
import json
import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

TZ = dt.timezone(dt.timedelta(hours=1))

# Area order around the circle = validated cyclic palette order (dataviz validator,
# adjacent pairs incl. the wrap pair, light and dark: CVD dE >= 11.1, normal >= 20.1).
AREA_ORDER = ["movmesh", "fv", "bench", "geom", "grav", "ism", "std"]
AREA_LIGHT = {"movmesh": "#257de0", "fv": "#f47230", "bench": "#00b894", "geom": "#f2a600",
              "grav": "#ee7fac", "ism": "#6a4ce2", "std": "#008a17"}
AREA_SHORT = {"movmesh": "Moving-mesh\nmethods", "fv": "Finite-volume\nnumerics", "bench": "Benchmarks &\nreference codes",
              "geom": "3D geometry, kinetics\n& boundaries", "grav": "Gravity &\ngalaxy models",
              "ism": "ISM cooling &\nstar formation", "std": "Units, standards\n& reproducibility"}
AREA_DARK = {"movmesh": "#338ced", "fv": "#e76624", "bench": "#00a888", "geom": "#d28e05",
             "grav": "#e24d8b", "ism": "#9887ef", "std": "#0aac23"}
# Code-growth stack, bottom -> top (validated adjacent order, both modes).
CODE_ORDER = ["2.5D MHD solver", "2D Voronoi mesh", "3D mesh & MHD", "Gravity & galaxies", "MPI, parallel & I/O"]
CODE_AREA = {"2.5D MHD solver": "fv", "2D Voronoi mesh": "movmesh", "3D mesh & MHD": "geom",
             "Gravity & galaxies": "grav", "MPI, parallel & I/O": "std"}

# Computing time, bottom -> top: column of compute_hours.csv, name, colour area
# (the first four areas of the validated order above).
COMPUTE = [("nnewl4", "Cluster nnewl4", "movmesh"), ("nnewl2", "Cluster nnewl2", "fv"),
           ("reana", "REANA", "bench"), ("github", "GitHub tests (estimate)", "geom")]

# Coding agents, bottom -> top, with an adjacent pair of the validated order.
AGENTS = [("Codex", "ism"), ("Claude", "std")]


def token_days(path):
    """Cached input, uncached input and output of each agent for every day.

    Some Claude logs were deleted. Only their sum up to one day is known, which
    is returned apart: it belongs to the running total and to no single day.
    """
    empty = lambda: {agent: [0, 0, 0] for agent, _ in AGENTS}
    found, undated = {}, dict(day=None, tokens=0)
    with open(path, newline="") as file:
        for row in csv.DictReader(file):
            values = [int(row[key]) for key in ("cached_input", "uncached_input", "output")]
            if "/" in row["date_utc"]:
                undated = dict(day=row["date_utc"].split("/")[1], tokens=sum(values))
            else:
                found.setdefault(row["date_utc"], empty())[row["agent"]] = values
    day, last = dt.date.fromisoformat(min(found)), dt.date.fromisoformat(max(found))
    rows = []
    while day <= last:
        rows.append(dict(found.get(day.isoformat(), empty()), day=day.isoformat()))
        day += dt.timedelta(days=1)
    return rows, undated


# Milestones shown in the timeline, animation and page. Curated by hand from the
# repository's commits and acceptance records; add new ones here when refreshing.
# kind: accept (scoped acceptance), goal (owner goal) or event (notable result);
# key: milestone name that implementation-map rows refer to; level: row in the
# static figure's milestone strip (0-3, chosen to avoid overlapping markers).
EVENTS = [
    dict(t="2026-11-04T09:46:00+01:00", kind="accept", key="M0", level=0, label="M0 specification accepted (AI review)"),
    dict(t="2026-11-11T13:01:00+01:00", kind="event", level=0, label="Standing-wave order 1.66 < 1.8: campaign stopped"),
    dict(t="2026-11-13T12:05:00+01:00", kind="event", level=1, label="Smooth-extrema limiter restores orders 1.96 / 1.88"),
    dict(t="2026-11-19T08:54:00+01:00", kind="event", level=0, label="Iterative projection becomes the standard solve"),
    dict(t="2026-11-22T00:37:00+01:00", kind="goal", level=1, label="Owner goal: 3D galaxy merger"),
    dict(t="2026-11-22T14:35:00+01:00", kind="accept", key="M1", level=0, label="M1 accepted: 214 fresh cases, 58 checks"),
    dict(t="2026-11-26T13:50:00+01:00", kind="accept", key="M2a", level=1, label="M2a accepted: static 3D Voronoi geometry"),
    dict(t="2026-11-27T18:14:00+01:00", kind="event", level=2, label="100 + 100 collisionless merger published"),
    dict(t="2026-11-27T20:42:00+01:00", kind="accept", key="M2b", level=0, label="M2b accepted: static 3D curl operators"),
    dict(t="2026-11-28T07:46:00+01:00", kind="event", level=3, label="M3 output identical on 1, 2 and 4 ranks"),
    dict(t="2026-11-28T16:25:00+01:00", kind="event", level=4, label="Moving 3D helix reaches spatial order 2.57"),
    dict(t="2026-11-29T10:48:00+01:00", kind="goal", level=0, label="Owner goal: cosmological structure formation"),
    dict(t="2026-12-04T21:06:26+01:00", kind="event", level=0, label="Smooth 3D moving-mesh controls reviewed"),
    dict(t="2026-12-07T00:45:16+01:00", kind="event", level=1, label="Deforming Alfvén wave reaches window 15"),
    dict(t="2026-12-09T13:45:56+01:00", kind="event", level=0, label="Six original C03 checks fail"),
    dict(t="2026-12-10T19:57:14+01:00", kind="event", level=1, label="Matched 3D power misses its target"),
    dict(t="2026-12-12T00:25:23+01:00", kind="event", level=0, label="Weighted Peano–Hilbert rank ownership"),
    dict(t="2026-12-12T22:45:34+01:00", kind="event", level=1, label="Adaptive 64² gas and matter on 96 cores"),
    dict(t="2026-12-12T22:55:58+01:00", kind="event", level=2, label="64³ particle TreePM force on 96 ranks"),
    dict(t="2026-12-12T23:23:42+01:00", kind="event", level=3, label="Drift recovers all six regular-grid checks"),
    dict(t="2026-12-12T23:52:04+01:00", kind="event", level=4, label="MPI restarts match. CFL schedules retry."),
    dict(t="2026-12-13T04:21:08+01:00", kind="event", level=5, label="32³ gas and matter cross on fixed sites"),
    dict(t="2026-12-13T16:05:24+01:00", kind="event", level=0, label="Local clocks through 3D face changes"),
    dict(t="2026-12-15T15:26:46+01:00", kind="event", level=0, label="Ten release geometry checks repeated"),
    dict(t="2026-12-16T05:27:48+01:00", kind="event", level=1, label="Gas and particle gravity timing review"),
    dict(t="2026-12-16T09:10:20+01:00", kind="event", level=2, label="Wave errors measured through W92"),
    dict(t="2026-12-16T15:31:57+01:00", kind="event", level=3, label="MPI flux checks and restart verified"),
    dict(t="2026-12-21T09:45:30+01:00", kind="event", level=0, label="128³ dark matter box restarts under MPI"),
    dict(t="2026-12-22T08:14:51+01:00", kind="event", level=1, label="Each rank owns its part of TreePM"),
    dict(t="2026-12-23T18:54:11+01:00", kind="event", level=2, label="F01 closed with four failures on record"),
    dict(t="2026-12-23T19:15:14+01:00", kind="event", level=3, label="Gas cells split and merge under self-gravity"),
    dict(t="2026-12-24T10:38:29+01:00", kind="event", level=4, label="Scaling measured on 1–8 nodes"),
    dict(t="2026-12-24T11:33:50+01:00", kind="event", level=5, label="Star formation and feedback in one gas cell"),
    dict(t="2026-12-24T14:18:40+01:00", kind="event", level=0, label="Orbital instability grows at the right rate"),
    dict(t="2026-12-24T21:27:49+01:00", kind="event", level=1, label="3D galaxy forms stars for 1 Gyr"),
    dict(t="2026-12-24T22:02:07+01:00", kind="event", level=6, label="Magnetic collapse passes at 32³"),
    dict(t="2026-12-24T23:39:00+01:00", kind="event", level=7, label="3D box with 64³ gas cells reaches today"),
    dict(t="2026-12-25T00:25:28+01:00", kind="event", level=8, label="128³ dark matter box reaches today"),
    dict(t="2026-12-25T21:49:06+01:00", kind="event", level=0, label="Bars compared with and without black holes"),
    dict(t="2026-12-26T01:22:44+01:00", kind="event", level=1, label="128³ gas box reaches redshift zero"),
    dict(t="2026-12-26T04:15:09+01:00", kind="event", level=2, label="Gas box, galaxy and dust scale to 96 ranks"),
    dict(t="2026-12-26T10:09:32+01:00", kind="event", level=3, label="Dust height fails the box-width check"),
    dict(t="2026-12-26T11:09:45+01:00", kind="event", level=4, label="All 12 full-period magnetic waves pass"),
    dict(t="2026-12-26T12:06:56+01:00", kind="event", level=5, label="M5 scientific source release tagged"),
    dict(t="2026-12-26T12:48:37+01:00", kind="event", level=6, label="3D sliding magnetic boundaries tested"),
    dict(t="2026-12-26T14:35:27+01:00", kind="event", level=7, label="MRI with cooling and gravity grows at 0.748 Ω"),
    dict(t="2026-12-26T15:04:29+01:00", kind="event", level=9, label="Dust equilibrium maps differ from Fig. 4"),
    dict(t="2026-12-26T15:12:53+01:00", kind="event", level=10, label="Fine disc fails sound-speed convergence"),
    dict(t="2026-12-26T15:15:56+01:00", kind="event", level=11, label="MRI saturation fails both grid comparisons"),
]


def loc_ticks(cumulative):
    """Leave headroom above the largest stacked sample, including earlier peaks."""
    top = max(20000, math.ceil(1.05 * cumulative[-1].max() / 20000) * 20000)
    return list(range(0, top + 1, 20000))


def events():
    return [dict(e, time=dt.datetime.fromisoformat(e["t"])) for e in EVENTS]


def time_range(data):
    """Plot range: midnight of the first commit's day to 6 h after the snapshot."""
    first = min(dt.datetime.fromisoformat(s["t"]) for s in data["series"])
    start = first.replace(hour=0, minute=0, second=0, microsecond=0)
    end = dt.datetime.fromisoformat(data["snapshot_time"]) + dt.timedelta(hours=6)
    return start, end


LIGHT = dict(surface="#ffffff", plane="#f9f9f9", ink="#191919", ink2="#666666", grid="#e7e7e7", axis="#c2c2c2")
DARK = dict(surface="#191919", plane="#0b0b0b", ink="#efefef", ink2="#9c9c9c", grid="#303030", axis="#474747")


def setup_fonts():
    names = {f.name for f in font_manager.fontManager.ttflist}
    for fam in ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"]:
        if fam in names:
            plt.rcParams["font.family"] = fam
            break
    plt.rcParams["svg.fonttype"] = "none"
    plt.rcParams["pdf.fonttype"] = 42


def load(path):
    with open(path) as fh:
        return json.load(fh)


def parse_t(s):
    return dt.datetime.fromisoformat(s)


def code_series(s):
    loc = dict(s["loc"])
    merged = {k: loc.get(k, 0) for k in ["2.5D MHD solver", "2D Voronoi mesh", "3D mesh & MHD", "Gravity & galaxies"]}
    merged["MPI, parallel & I/O"] = loc.get("MPI & parallel", 0) + loc.get("I/O", 0)
    return merged


R_PRIMARY = 0.215
R_IN, R_OUT, R_NAMED = 0.30, 0.80, 0.95
GAP_DEG = 5.5
TOP_GAP_DEG = 30.0


def layout(data):
    """Radial layout: one angular slot per work, grouped in area sectors.

    Cited works: radius shrinks with log strength (strongest nearest the code).
    Named-only works: outer ring.  Returns pos[id] = dict(x, y, a, r) and sectors.
    """
    works = {w["id"]: w for w in data["works"]}
    S = {wid: data["final"][wid]["strength"] for wid in works}
    cited_ids = [w for w in works if works[w]["kind"] != "named" and works[w]["area"] != "primary"]
    smax = max(S[w] for w in cited_ids)
    per_area = {a: [w for w in works.values() if w["area"] == a] for a in AREA_ORDER}
    n_total = sum(len(v) for v in per_area.values())
    gap = math.radians(GAP_DEG)
    top_gap = math.radians(TOP_GAP_DEG)
    step = (2 * math.pi - gap * (len(AREA_ORDER) - 1) - top_gap) / n_total
    theta = math.pi / 2 - top_gap / 2
    pos, sectors = {}, {}
    for area in AREA_ORDER:
        ws = per_area[area]
        n = len(ws)
        slots = [theta - (i + 0.5) * step for i in range(n)]
        cited = sorted([w for w in ws if w["kind"] != "named"], key=lambda w: (-S[w["id"]], w["id"]))
        named = sorted([w for w in ws if w["kind"] == "named"], key=lambda w: (-S[w["id"]], w["id"]))
        # cited works fill the central slots, strongest in the middle; named works take the edges
        nc = len(cited)
        lo = (n - nc) // 2
        central = list(range(lo, lo + nc))
        mid = (lo + lo + nc - 1) / 2
        order = sorted(central, key=lambda i: (abs(i - mid), i))
        for w, i in zip(cited, order):
            norm = math.log1p(S[w["id"]]) / math.log1p(smax)
            r = R_IN + (R_OUT - R_IN) * (1 - norm)
            pos[w["id"]] = dict(a=slots[i], r=r)
        edge = [i for i in range(n) if i not in central]
        for w, i in zip(named, edge):
            pos[w["id"]] = dict(a=slots[i], r=R_NAMED)
        sectors[area] = dict(a0=theta, a1=theta - n * step, mid=theta - n * step / 2, n=n)
        theta -= n * step + gap
    pos["P26"] = dict(a=math.pi / 2, r=R_PRIMARY)
    for p in pos.values():
        p["x"] = p["r"] * math.cos(p["a"])
        p["y"] = p["r"] * math.sin(p["a"])
    return pos, sectors, S, smax


def node_diam(S, smax, kind):
    """Marker diameter in points (>= 8 px at 160 dpi ~ 6 pt)."""
    if kind == "named":
        return 6.5 + 10.0 * math.sqrt(min(S, 400) / 400.0)
    return 6.5 + 17.0 * math.sqrt(S / smax)


def fmt_int(n):
    return f"{n:,}"
