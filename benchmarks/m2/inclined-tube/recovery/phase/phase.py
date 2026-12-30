"""Compare the accepted tube diagnostics by clock time and by phase within a cell."""
import argparse
import csv
import json
import math
from pathlib import Path

from extract import METRICS, TERMS, checked, require

PANELS = "28eb05f255719eeb5a49ff3ebf95aa345bd6f344c040c618bd48a9adab2ce17c"
PAGE = {
    16: "933ee742fda5361be1a2cd2fb1b7b9d2a1dc312b3dd573f54b5ec8e6121c9b28",
    32: "9ba88c892ad3624efb05fef9e19bf7f05b4cdfb809a38b36585f946b017aaaf6",
}
SIDES = (16, 32)
CASES = ("drift", "jump", "local")
TIMES = range(65)


def reading(points, t, dx, dy, logarithmic):
    """Points are (time, ratio). dy is a half stroke in linear or log ordinate."""
    if not points[0][0] <= t <= points[-1][0]:
        return None
    scale = math.log if logarithmic else float
    invert = math.exp if logarithmic else float
    def at(x):
        for (a, y), (b, z) in zip(points, points[1:]):
            if a <= x <= b:
                return scale(y)+(scale(z)-scale(y))*((x-a)/(b-a))
        raise ValueError("outside drawing")
    left = max(points[0][0], t-dx)
    right = min(points[-1][0], t+dx)
    heights = [at(left), at(right), *(scale(y) for x, y in points if left < x < right)]
    return [invert(at(t)), invert(min(heights)-dy), invert(max(heights)+dy)]


def printed():
    curves = list(csv.DictReader(checked("figure-15.csv", PANELS).decode().splitlines()))
    out = {}
    for n in SIDES:
        side = json.loads(checked(f"page{n}.json", PAGE[n]))
        for metric, panel, group in (("energy", "B2", "energy_over_initial"),
                                     ("axial", "Bz", "mean_abs_axial_over_initial_rms")):
            path = [r for r in curves if (r["panel"], r["mesh"], r["N"]) == (panel, "fixed", str(n))]
            coords = [(float(v["t"]), float(v["ratio"])) for v in path]
            require(all(a[0] < b[0] for a, b in zip(coords, coords[1:])), "drawn path")
            logarithmic = panel == "Bz"
            value = math.log if logarithmic else float
            # Map the original page line width back into panel points.
            pad = side[group]["stroke_width_pt"]/(2*.60846)
            def extent(col):
                return abs(float(path[-1][col])-float(path[0][col]))
            (a, y), (b, z) = coords[0], coords[-1]
            dx = pad*(b-a)/extent("x_pt_from_left")
            dy = pad*abs(value(z)-value(y))/extent("y_pt_from_top")
            trace = [reading(coords, i/1024, dx, dy, logarithmic) for i in TIMES]
            old = side[group]["readings"][0]
            ref = [old["estimate"], *old["reading_range"]]
            error = max(abs(x-y) for x, y in zip(trace[-1], ref))
            require(old["time"] == 1/16 and error <= 1e-6, "stroke calibration")
            out.setdefault(str(n), {})[metric] = dict(trace=trace, calibration=error,
                                                      visible_from=coords[0][0])
    return out


def chord(samples):
    require(len(samples) in (65, 129), "incomplete traversal")
    base, residual, bounds = [], [], []
    for first in range(0, len(samples)-1, 64):
        lo, hi = samples[first], samples[first+64]
        line = [((64-i)*lo+i*hi)/64 for i in TIMES]
        dev = [samples[first+i]-line[i] for i in TIMES]
        bounds.append([min(dev), max(dev)])
        start = 1 if first else 0
        base.extend(line[start:])
        residual.extend(dev[start:])
    lower = [bounds[0][0]]*65
    upper = [bounds[0][1]]*65
    if len(bounds) == 2:
        lower[-1], upper[-1] = min(lower[-1], bounds[1][0]), max(upper[-1], bounds[1][1])
        lower.extend([bounds[1][0]]*64)
        upper.extend([bounds[1][1]]*64)
    return dict(base=base, residual=residual, lower=lower, upper=upper, bounds=bounds)


def signs(values):
    return dict(positive=sum(x > 0 for x in values), negative=sum(x < 0 for x in values),
                minimum=min(values), maximum=max(values))


def difference(a, b, visible):
    ca, cb = chord(a), chord(b)
    rows = []
    for i in TIMES:
        base = cb["base"][2*i]-ca["base"][i]
        residual = cb["residual"][2*i]-ca["residual"][i]
        lower = base+cb["lower"][2*i]-ca["upper"][i]
        upper = base+cb["upper"][2*i]-ca["lower"][i]
        delta = b[2*i]-a[i]
        require(lower-1e-12 <= delta <= upper+1e-12 and
                abs(delta-base-residual) < 1e-12, "phase closure")
        rows.append([delta, base, residual, lower, upper])
    shown = [rows[i] for i in visible]
    summary = dict(aligned=signs([r[0] for r in shown]),
                   residual=signs([r[2] for r in shown]),
                   upper=signs([r[4] for r in shown]),
                   lower=signs([r[3] for r in shown]),
                   extrema=ca["bounds"]+cb["bounds"],
                   same_phase=[signs([b[offset+i]-a[i] for i in range(1, 65)])
                               for offset in (0, 64)])
    return rows, summary


def intervals(a, b):
    visible = [i for i in range(1, 65) if a[i] is not None and b[i] is not None]
    gaps = [b[i][0]-a[i][0] for i in visible]
    return visible, dict(aligned=signs(gaps), lowest_fine_minus_highest_coarse=signs(
        [b[i][1]-a[i][2] for i in visible]))


def assemble():
    paper = json.loads(Path("paper.json").read_bytes())
    curves, checks = {}, {}
    for n in SIDES:
        pair = {}
        for case in ("local", "jump"):
            key = case+str(n)
            raw = json.loads(Path(key+".json").read_bytes())
            require(raw["case"] == key, "wrong case")
            checks[key] = raw["maximum_archive_error"]
            for name, row in raw["curves"].items():
                require(pair.setdefault(name, row) == row, "different Drift series")
            if case == "local":
                seed = raw["initial_b2"]
            require(raw["initial_b2"] == seed, "different seed")
        curves[n] = pair
    summary = {}
    samples = [dict(t=i/1024, phase=[[k*i % 64/64, k*i % 64/64, 2*k*i % 64/64]
                                     for k in (1, 2)]) for i in TIMES]
    for metric in METRICS:
        coarse, fine = [paper[str(n)][metric]["trace"] for n in SIDES]
        visible, counts = intervals(coarse, fine)
        require(visible == list(range(32 if metric == "axial" else 1, 65)), "visible times")
        summary[metric] = dict(visible=visible, paper=counts)
        for i in TIMES:
            samples[i][metric] = dict(paper=[coarse[i], fine[i]])
        for case in CASES:
            a, b = [curves[n][case][metric] for n in SIDES]
            score = {}
            rows = {}
            for j, k in enumerate(TERMS[:len(a[0])]):
                rows[k], score[k] = difference([r[j] for r in a], [r[j] for r in b], visible)
            for i, sample in enumerate(samples):
                delta = [v[i][0] for v in rows.values()]
                require(abs(delta[0]-delta[1]-delta[2]) < 1e-10, "matched signed closure")
                sample[metric][case] = dict(values=[a[i][0], b[2*i][0]], delta=delta,
                                            phase_split=rows["final"][i][1:])
            score["intervals"] = []
            for u, v in ((0, 32), (32, 48), (48, 64), (32, 64)):
                score["intervals"].append(dict(start=u, end=v,
                    changes={k: rec[v][0]-rec[u][0] for k, rec in rows.items()}))
            summary[metric][case] = score
    calibration = {n: {k: v["calibration"] for k, v in row.items()} for n, row in paper.items()}
    return dict(summary=summary, samples=samples, calibration=calibration, checks=checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("part", choices=("paper", "comparison"))
    mode = parser.parse_args().part
    print(json.dumps(printed() if mode == "paper" else assemble(),
                     allow_nan=False, sort_keys=True, indent=2))
