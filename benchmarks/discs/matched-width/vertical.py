"""Replay paired picture, history and optional REANA dust moment measurements."""

import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import sys
import tempfile

from capture import CASES, CHECKPOINTS, command

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/"dust-layers"
sys.path.insert(0, str(HERE.parent/"dust-flux"))
import reduce_flux as flux  # noqa: E402

HISTORY = ("time steps cells mass sound pressure reynolds gravity moving energy owed height densest "
           "lightest heaviest cooled added repeated dust dust_height dustiest dust_densest seconds").split()
BINARY = "f380410ee8cb656920d91e6627acd7a73d32d2f7f0508d680872588ead66ca9c"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def history(text, first, last):
    data = list(csv.reader(io.StringIO(text), delimiter="\t"))
    require(len(data) == last-first+1, "wrong sample count")
    rows = []
    for i, raw in enumerate(data, first):
        row = dict(zip(HISTORY, map(float, raw)))
        require(len(raw) == len(HISTORY) and all(map(math.isfinite, row.values()))
                and row["time"] == i/10 and min(row[k] for k in ("mass", "dust", "cells", "pressure")) > 0
                and (not rows or (row["steps"] > rows[-1]["steps"] and row["cells"] == rows[0]["cells"])),
                f"invalid row {i}")
        rows.append(row)
    return rows


def read_history(n):
    path = OLD/"rows"/f"{n.lower()}.tsv.gz"
    head, body = gzip.decompress(path.read_bytes()).decode("ascii").split("\n", 1)
    require(head.split() == HISTORY, "unknown history")
    return history(body, 0, 2000 if n == "D" else 1000)


def energy(rows):
    def delta(k):
        return rows[-1][k]-rows[0][k]

    def mean(k):
        return flux.mean([r[k] for r in rows])

    def height(m, h):
        return math.sqrt(flux.mean([r[m]*r[h]**2 for r in rows])/mean(m))

    def drift(m):
        return max(abs(r[m]/rows[0][m]-1) for r in rows)

    stress = mean("reynolds")+mean("gravity")
    work = 1.5*stress*delta("time")
    lost = delta("cooled")
    require(lost > 0, "missing cooling")
    residual = (delta("energy")+delta("owed")+lost-delta("added")-work)/lost
    return dict(first=rows[0]["time"], last=rows[-1]["time"], residual=residual, cooled=lost,
                work=work, stored=delta("energy")+delta("owed"), added=delta("added"),
                energy_ok=abs(residual) < 0.05, mass_drift=max(drift("mass"), drift("dust")),
                stress_over_pressure=stress/mean("pressure"), gas=height("mass", "height"),
                dust=height("dust", "dust_height"), sound=mean("sound"))


def regression(frames):
    """Trapezoid time, equal height weights. Covariance is formed before pooling."""
    samples = []
    for i, p in enumerate(frames):
        for j, z in enumerate(flux.Z):
            if 0 < abs(z) <= 1:
                c, k = p["C"][j], p["K"][j]
                if c is None or k is None:
                    return None
                sign = 1 if z > 0 else -1
                w = 1 if i in (0, len(frames)-1) else 2
                samples.append((sign*c, sign*k, w))

    def mean(f):
        return math.fsum(w*f(c, k) for c, k, w in samples)/sum(w for _, _, w in samples)

    slope = flux.quotient(-mean(lambda c, k: c*k), mean(lambda c, k: k*k))
    rms2 = mean(lambda c, k: c*c)
    rel = None if slope is None or not rms2 else math.sqrt(mean(lambda c, k: (c+slope*k)**2)/rms2)
    return dict(C_out=mean(lambda c, k: c), K_out=mean(lambda c, k: k), slope=slope, relative_rms=rel,
                opposed=sum(c*k < 0 for c, k, _ in samples), total=len(samples),
                opposed_fraction=mean(lambda c, k: c*k < 0), zero_K=sum(k == 0 for _, k, _ in samples))


def moment(parts):
    mass = math.fsum(p["mass"] for p in parts)
    second = math.fsum(p["second"] for p in parts)/mass
    result = {}
    for side in ("1", "2", "5"):
        a, b = [math.fsum(p["tiles"][side][i] for p in parts)/mass for i in range(2)]
        require(min(a, b) >= 0 and math.isclose(a+b, second, rel_tol=1e-11), "tile identity")
        result[side] = dict(within=a, displacement=b)
    return dict(second=second, tiles=result)


def pictures(parts, n, rows):
    require([p["time"] for p in parts] == list(range(50, 101, 2)), "missing pictures")
    require(parts[-1]["restart"] == CHECKPOINTS[20 if n == "D" else 40], "wrong checkpoint")
    estimates, gas, dust = [], [], []
    for p in parts:
        row = rows[int(p["time"]*10)]
        require(row["cells"] == p["count"], "wrong number of sites")
        for species, key in (("gas", "height"), ("dust", "dust_height")):
            m = p[species]
            require(abs(math.sqrt(m["second"]/m["mass"])-row[key]) < 5.2e-6, "centroid mismatch")
        require(len(p["bins"]) == 61 and len(p["layers"]) == 60, "wrong binning")
        g, d = zip(*[(g/v, d/v) for v, g, d in p["bins"]])
        estimates.append(flux.heights(g, d))
        gas.append(g)
        dust.append(d)

    def average(values):
        return math.fsum(values)/len(values) if None not in values else None

    def rms(i):
        masses = [math.fsum(p["layers"][j][i] for p in parts) for j in range(60)]
        return math.sqrt(math.fsum(m*((j+0.5)/10-3)**2 for j, m in enumerate(masses))/math.fsum(masses))

    def profile(frames):
        return [average(col) for col in zip(*frames)]

    measured = dict(gas_height=rms(0), dust_height=rms(1),
                    **{k: average([p[k] for p in parts]) for k in ("cell", "sound", "w2")})
    with (OLD/"layers.tsv").open() as stream:
        target, = [r for r in csv.DictReader(stream, delimiter="\t") if r["run"] == n.lower() and r["start"] == "50"]
    error = max(abs(v/float(target[k])-1) for k, v in measured.items())
    require(error <= 1e-5, "old layer measurement mismatch")
    mean = {k: average([h[k] for h in estimates]) for k in estimates[0]}
    return dict(**measured, rms_ratio=measured["dust_height"]/measured["gas_height"],
                cells=measured["dust_height"]/measured["cell"], max_replay_error=error,
                mean=mean, ratio_of_means=flux.quotient(mean["Hd"], mean["Hg"]),
                from_mean_profiles=flux.heights(profile(gas), profile(dust)), instantaneous=estimates,
                **{s: moment([p[s] for p in parts]) for s in ("gas", "dust")})


def compare(d, w):
    ratios = {k: w[k]/d[k] for k in ("dust_height", "gas_height", "rms_ratio", "sound", "w2")}
    ratios["gas_over_sound"] = ratios["gas_height"]/ratios["sound"]
    shares = {}
    for species in ("gas", "dust"):
        delta = w[species]["second"]-d[species]["second"]
        shares[species] = {side: flux.quotient(w[species]["tiles"][side]["displacement"]
                                             - d[species]["tiles"][side]["displacement"], delta)
                           for side in ("1", "2", "5")}
    return dict(ratios=ratios, logs={k: math.log(v) for k, v in ratios.items()},
                displacement_share_of_second_moment_delta=shares,
                height_checks={s: abs(ratios[s]-1) < 0.15 for s in ("dust_height", "gas_height")},
                both_resolved=min(d["cells"], w["cells"]) >= 1.5)


def capture(case, parts, old):
    mode, width, _ = CASES[case]
    path = HERE/"logs"/(case+".txt")
    receipt, = json.loads((HERE/"logs"/("run"+case+".json")).read_text())
    require(digest(path) == receipt["output_sha256"] and receipt["inputs"]["solver"] == BINARY
            and receipt["inputs"]["capture.py"] == digest(HERE/"capture.py")
            and receipt["args"] == ["python3", "-B", "capture.py", case]
            and receipt["cpu"] == receipt["threads"] == 24 and receipt["memory"] == "32Gi",
            "wrong workflow")
    data = json.loads(path.read_bytes())
    require(data["case"] == case and data["args"] == command(case) and data["binary"] == BINARY,
            "wrong solver or case")
    saved = mode == "saved"
    if saved:
        require(receipt["inputs"]["saved"] == CHECKPOINTS[width], "unregistered checkpoint")
        rows = [old[1000]]+history(data["history"], 1001, 1004)
        moments = [parts[-1]["flux"]]
        steps = range(1001, 1005)
    else:
        head, body = data["history"].split("\n", 1)
        require(head.split() == HISTORY, "wrong history")
        rows, moments, steps = history(body, 0, 4), [], range(5)
    frames = data["frames"]
    require(set(frames) == {f"dust-{i:08d}.tsv" for i in steps}, "missing frame")
    with tempfile.TemporaryDirectory() as tmp:
        for i in steps:
            name = f"dust-{i:08d}.tsv"
            (Path(tmp)/name).write_text(frames[name])
            moments.append(flux.read_frame(Path(tmp), i))
    area = width**2
    totals = [[math.fsum(col) for col in zip(*frame)] for frame in moments]
    volume = [abs(v/(6*area)-1) for v, *_ in totals]
    drift = max(abs(s[k]/totals[0][k]-1) for s in totals for k in (1, 2))
    match = max(abs(s[k]/area-row[name]) for row, s in zip(rows, totals)
                for k, name in [(1, "mass"), (2, "dust")])
    require(max(volume[int(saved):]) < 1e-10 and volume[0] < 1e-6 and drift < 1e-9 and match < 1e-9
            and all(min(b[:3]) > 0 for f in moments for b in f), "inventory or volume")
    profiles = [flux.profiles(m) for m in moments]
    heights = [flux.heights(p["gas"], p["dust"]) for p in profiles]
    means = flux.statistics({k: [r[k] for r in heights] for k in heights[0]})
    bins = []
    for j in range(61):
        stats = flux.statistics({k: [p[k][j] for p in profiles] for k in profiles[0]})
        bins.append(dict(**stats, from_means=flux.diffusion(stats["mean"]["C"], stats["mean"]["K"])))
    means["from_mean_profiles"] = flux.heights(*[[b["mean"][k] for b in bins] for k in ("gas", "dust")])
    means["ratio_of_means"] = flux.quotient(means["mean"]["Hd"], means["mean"]["Hg"])
    diff = None
    if saved and width == 20:
        diff = {k: max(abs(a[k]-b[k]) for a, b in zip(rows[1:], old[1001:1005])) for k in HISTORY[:-1]}
    return dict(volume_errors=volume, drift=drift, mass_discrepancy=match, heights=means,
                regression=regression(profiles), energy=energy(rows), bins=bins, archive_delta=diff,
                samples=[dict(time=row["time"], **h, **regression([p]))
                         for row, h, p in zip(rows, heights, profiles)])


def report(include_runs):
    archive = HERE/"pictures.json.gz"
    data = json.loads(gzip.decompress(archive.read_bytes()))
    result = dict(sha256={p.name: digest(p) for p in
                          (archive, OLD/"layers.tsv", OLD/"rows/d.tsv.gz", OLD/"rows/w.tsv.gz")})
    for n in ("D", "W"):
        rows = read_history(n)
        windows = [(20, 50), (50, 100), (20, 100)]+[(i, i+10) for i in range(50, 100, 10)]
        p = flux.profiles(data[n][-1]["flux"])
        result[n] = dict(original=energy(rows[200:]), pictures=pictures(data[n], n, rows),
                         windows=[energy(rows[a*10:b*10+1]) for a, b in windows],
                         endpoint=dict(**flux.heights(p["gas"], p["dust"]), **regression([p]), bins=p))
    result["comparison"] = compare(*(result[n]["pictures"] for n in ("D", "W")))
    stress = [result[n]["windows"][1]["stress_over_pressure"] for n in ("D", "W")]
    result["comparison"].update(stress_ratio=stress[1]/stress[0], stress_ok=abs(stress[1]/stress[0]-1) < 0.2)
    if include_runs:
        runs = {}
        for case, (_, width, _) in CASES.items():
            n = "D" if width == 20 else "W"
            runs[case] = capture(case, data[n], read_history(n))
        result["runs"] = runs
    return result


if __name__ == "__main__":
    print(json.dumps(report("--archive-only" not in sys.argv), sort_keys=True, indent=2, allow_nan=False))
