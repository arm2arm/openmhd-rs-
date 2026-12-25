#!/usr/bin/env python3
"""Print the measured tables of RESULTS.md from the archived campaign."""

import json
import math
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAMPAIGN = "tests/reference/m2c_c03_initial/c03-campaign-20261208-a02"
DATA = HERE.parents[2] / CAMPAIGN


def load(name):
    return json.loads((DATA / f"{name}.json").read_text())


def archived(*names):
    with tarfile.open(DATA / "evidence.tar.gz") as archive:
        return [json.load(archive.extractfile(name)) for name in names]


def tex(value):
    if value == 0:
        return "0"
    mantissa, exponent = f"{value:.1e}".split("e")
    return rf"${mantissa}\times10^{{{int(exponent)}}}$"


def figures(value, digits):
    """Fixed notation with a number of significant digits."""
    return f"{value:.{digits - 1 - math.floor(math.log10(value))}f}"


GATES = (
    ("Gas budgets, normalized", "budget_error", "$10^{-10}$"),
    ("Mean field over field scale", "mean_error", "$10^{-9}$"),
    ("Geometric conservation", "gcl_error", "$10^{-12}$"),
    ("Projection residual", "projection_residual", "$10^{-9}$"),
)


def label(name):
    """Name a phase 1 run as the page does."""
    family, *_, size, motion = name.replace("-boost-", "-").split("-")
    kind = "`tube_z`" if "tube_z" in name else "sphere" if "sphere" in name else family
    tail = {"rigid": " rigid", "b1": " boost $b_1$", "b2": " boost $b_2$", "fixed": ""}[motion]
    return f"{kind} ${size[1:]}^3${tail}"


def stages():
    runs = load("phase1")["runs"]
    for title, key, limit in GATES:
        name, run = max(runs.items(), key=lambda item: item[1][f"maximum_{key}"])
        print(f"| {title} | {tex(run[f'maximum_{key}'])} | {label(name)} | {limit} |")
    names = {min(runs, key=lambda n: runs[n][f"minimum_{k}"]) for k in ("density", "pressure")}
    (name,) = names
    low = [figures(runs[name][f"minimum_{key}"], 3) for key in ("density", "pressure")]
    print(f"| Minimum density, pressure | {', '.join(low)} | {label(name)} | $>0$ |")


def boosts():
    runs = load("phase1")["boosts"]
    for key, name in (
        ("blast", "Blast"),
        ("vortex", "Vortex"),
        ("advection-sphere", "Advected sphere"),
        ("advection-tube_z", "Advected `tube_z`, magnetic"),
    ):
        pair = [runs[f"{key}-n16-boost-{b}"] for b in ("b1", "b2")]
        (limit,) = {run["limit"] for run in pair}
        cells = [tex(run["maximum"]) for run in pair]
        print(f"| {name} | {cells[0]} | {cells[1]} | $10^{{{round(math.log10(limit))}}}$ |")


def ladders():
    cases = [(field, motion) for field in ("tube_z", "sphere") for motion in ("fixed", "rigid")]
    names = [f"phase0-1/reviews/ladder-{field}-{motion}.json" for field, motion in cases]
    for (field, motion), ladder in zip(cases, archived(*names), strict=True):
        errors = [f"{level['l1_error_interval_over_scale'][1]:.4f}" for level in ladder["levels"]]
        trend = ladder["trend"]
        if field == "sphere":
            rule = f"order lower bound {trend['order_interval'][0]:.3f} ≥ 1.8"
            assert ladder["passed"] == (trend["order_interval"][0] >= 1.8)
        else:
            rule = "strict decrease"
            assert ladder["passed"] == all(trend["adjacent_errors_strictly_decrease"])
        title = ("Sphere" if field == "sphere" else "`tube_z`") + ", " + motion
        verdict = "Pass" if ladder["passed"] else "Fail"
        print(
            f"| {title}{' rest' * (motion == 'rigid')} |",
            " | ".join([*errors, rule, f"**{verdict}**"]),
            "|",
        )


def checks(*names):
    rows = [load("phase2")["rows"][name] for name in names]
    runs = archived(*(f"phase2/runs/{name}/stitched.json" for name in names))
    review = {"blast-n64-fixed": 1544, "blast-n64-rigid": 1545, "vortex-n64-fixed": 1558}
    low = archived(*(f"phase2/runs/{name}/review-{review[name]}.json" for name in names))
    for title, key, limit in GATES:
        cells = [tex(run["physical"]["stages"][f"maximum_{key}"]) for run in runs]
        print(f"| {title} |", " | ".join([*cells, limit]), "|")
    cells = [
        ", ".join(
            tex(x) if x < 1e-3 else figures(x, 3)
            for x in (run["minimum_density"], run["minimum_pressure"])
        )
        for run in low
    ]
    print("| Minimum density, pressure |", " | ".join([*cells, "$>0$"]), "|")
    cells = [f"{row['minimum_cfl_to_dt']:.3f}" for row in rows]
    print("| Smallest CFL limit over step |", " | ".join([*cells, "reported"]), "|")
    values = [row["divergence"]["face_limited"] for row in rows]
    cells = [tex(x) if x < 1e-3 else figures(x, 3) for x in values]
    print("| Divergence, face-limited dimensionless RMS |", " | ".join([*cells, "0.1"]), "|")


NAMES = {
    "dens": "Density",
    "mom1": "Momentum $x$",
    "mom2": "Momentum $y$",
    "mom3": "Momentum $z$",
    "Etot": "Total energy",
    "press": "Gas pressure",
    "gas_energy": "Gas energy",
    "Bcc1": "$B_x$",
    "Bcc2": "$B_y$",
    "Bcc3": "$B_z$",
    "magnetic_vector": "Field vector",
    "magnetic_energy": "Magnetic energy",
}


def reference(fixture):
    record = json.loads((HERE / "reference_accuracy_v1.json").read_text())
    return record["fixtures"][fixture]["spatial_l1"]["32_to_64"]


def blast():
    rows = load("phase2")["rows"]
    fixed, rigid = (rows[f"blast-n64-{m}"]["accuracy"]["fields"] for m in ("fixed", "rigid"))
    coarse = reference("periodic-blast-v1")
    for key, name in NAMES.items():
        if key in ("mom3", "Bcc3"):
            continue
        name += {"mom1": " (and $z$)", "Bcc1": " (and $B_z$)"}.get(key, "")
        limit = fixed["limits"][key]
        cells = [figures(limit, 3)]
        for run in (fixed, rigid):
            error = run["errors"][key]
            shown = f"{error:.5f}" if key == "dens" else figures(error, 3)
            cells += [shown, f"{error / limit:.2f}"]
        cells.append(figures(coarse[key], 3))
        print(f"| {name} |", " | ".join(cells), "|")


def regions():
    fields = load("diagnosis-phase2")["blast"]["fixed"]["fields"]
    for key in ("magnetic_vector", "magnetic_energy", "dens", "press", "Etot"):
        parts = [fields[key]["regions"][name] for name in ("cavity", "front", "ambient")]
        columns = [[f"{part['share']:.2f}" for part in parts]]
        for scale in ("ct64_ct128", "ct32_ct64"):
            columns.append([f"{part['voronoi_ct128'] / part[scale]:.2f}" for part in parts])
        print(f"| {NAMES[key]} |", " | ".join(" / ".join(cells) for cells in columns), "|")


def vortex():
    fields = load("phase2")["rows"]["vortex-n64-fixed"]["accuracy"]["fields"]
    coarse = reference("periodic-orszag-tang-v1")
    for key, name in NAMES.items():
        error, limit = fields["errors"][key], fields["limits"][key]
        last = coarse[key]
        cells = [
            f"{limit:.5f}",
            f"{error:.5f}",
            f"{error / limit:.2f}",
            f"{last:.4f}" if last >= 0.1 else f"{last:.5f}",
            f"{error / last:.2f}",
        ]
        print(f"| {name} |", " | ".join(cells), "|")


TABLES = {f.__name__: f for f in (stages, boosts, ladders, checks, blast, regions, vortex)}
TABLES[sys.argv[1]](*sys.argv[2:])
