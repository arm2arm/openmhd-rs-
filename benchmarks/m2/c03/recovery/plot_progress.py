"""Summarize the six original failures from published C03 recovery receipts.

Pending means that no endpoint review is archived. A diagnostic
at 32³ can never fill one of the registered 64³ positions.
"""
import argparse
import gzip
import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from matplotlib.ticker import PercentFormatter
import numpy as np


ROOT = Path(__file__).resolve().parents[4] / "tests/reference"
ARCHIVE = ROOT / "m2_c03_recovery"
BUILDS = {"Resolved": "ae975aa17c", "Guide": "f9395b2ddf", "Slip": "fbe4515eb7",
          "Centered": "cb0f4e90f5", "Drift": "bdeda42e1f"}
CASES = ("sphere-fixed", "sphere-rigid-rest", "blast-n64-fixed", "blast-n64-rigid",
         "vortex-n64-fixed", "vortex-n64-rigid")
FIELDS = ("mom1", "Etot", "Bcc1")
LABELS = ["x momentum", "Total energy", "Bₓ", "Spectrum"]


def read(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix == ".gz" else data)


def original():
    document = read(ROOT / "m2c_c03_initial/c03-campaign-20261208-a02/verification.json")
    gates = {r["gate"]: r for r in document["gates"]}
    spheres = gates["field advection sphere ladder (fixed, rigid)"]["measured"]
    blasts = gates["blast 64^3 spectrum"]
    fixed = gates["vortex 64^3 fixed spectrum"]
    rigid = gates["vortex 64^3 rigid rest positivity"]
    frames = ("fixed", "rigid")
    failed = ([spheres[m] < 1.8 for m in frames] +
              [blasts["measured"][m] > blasts["limit"] for m in frames] +
              [fixed["measured"]["fixed"] > fixed["limit"], rigid["verdict"] == "fail"])
    if not all(failed):
        raise ValueError("unexpected historical baseline")
    return [False] * len(failed)


def verdicts():
    rows = {"9 Dec": original()}
    for name, revision in BUILDS.items():
        folder = ARCHIVE / revision
        stage = read(folder / "diagnostics.json.gz")
        controls = read(folder / "prerequisites.json")
        if not (controls["passed"] and controls["build"] == stage["build"]
                and stage["build"]["source"].startswith(revision) and stage["staging_passed"]
                and len(stage["cases"]) == 24 and len(stage["ladders"]) == 4 and len(stage["boosts"]) == 8):
            raise ValueError(f"{name} needs a complete staging review")
        values = [stage["ladders"][key]["passed"] for key in CASES[:2]]
        for key in CASES[2:]:
            path = folder / (key + ".json.gz")
            if not path.exists():
                values.append(None)
                continue
            report = read(path)
            case = report["case"]
            if case["source"] != stage["build"]["source"] or case["matrix"] != key or case["flag"] != controls["flag"]:
                raise ValueError(f"mismatched {revision} {key}")
            values.append(report["passed"])
        if (folder / "outcome.json").exists():
            summary = read(folder / "outcome.json")
            if summary["six"] != dict(zip(CASES, values)) or summary["build"] != stage["build"]:
                raise ValueError(f"inconsistent aggregate for {revision}")
        rows[name] = values
    return rows


def pilots():
    values = {}
    for name in ("Guide", "Slip", "Centered", "Drift"):
        folder = ARCHIVE / BUILDS[name]
        r = read(folder / "rigid32.json")["vortex"] if name == "Drift" else read(folder / "newton-rigid32.json")
        case = r["case"]
        if not (r["physical"]["passed"] and case["n"] == 32 and case["motion"] == "rigid-rest"
                and case["source"].startswith(folder.name) and case["fixture"] == "periodic-orszag-tang-v1"):
            raise ValueError("expected rigid 32³ vortex diagnostic")
        values[name] = np.array([r["errors"][k] for k in FIELDS] + [r["spectrum"]])
    return values


def endpoint_margins(name):
    report = read(ARCHIVE / BUILDS[name] / "vortex-n64-rigid.json.gz")
    accuracy = report["measurement"]["reference_accuracy"]
    fields, spectrum = accuracy["fields"], accuracy["spectrum"]
    return 100 * (np.array([fields["errors"][k] / fields["limits"][k] for k in FIELDS]
                          + [spectrum["error"] / spectrum["limit"]]) - 1.)


def draw(path):
    rows, early = verdicts(), pilots()
    ink, muted, grid = "#102740", "#465D71", "#DCE5ED"
    plt.rcParams.update({"text.color": ink, "axes.labelcolor": muted, "xtick.color": muted,
                         "ytick.color": muted, "font.family": "DejaVu Sans", "font.size": 11})
    fig = plt.figure(figsize=(11.6, 8.6), facecolor="white")
    fig.text(.055, .949, "OpenMHD-RS   /   3D validation", weight="bold", size=21)
    fig.text(.055, .902, "Six previously failed cases  •  Each row uses a single solver build", size=13, weight="bold")
    ax = fig.add_axes([.055, .515, .90, .36])
    ax.set_xlim(-1.48, 6.53)
    ax.set_ylim(len(rows) - .55, -1.34)
    ax.axis("off")
    labels = [f"{problem}\n{frame}" for problem in ("Sphere", "Blast", "Vortex") for frame in ("fixed", "rigid")]
    for j, label in enumerate(labels + ["Passed"]):
        ax.text(j, -.94, label, ha="center", va="center", color=muted, fontsize=10)
    styles = {True: ("#D5EFE6", "#006559", "Pass"), False: ("#FBE3D6", "#9C3610", "Fail"),
              None: ("#E7ECF2", "#485F78", "Pending")}
    for i, (name, values) in enumerate(rows.items()):
        ax.text(-1.47, i, name, weight="bold", va="center", size=12)
        for j, value in enumerate(values):
            background, color, label = styles[value]
            ax.add_patch(FancyBboxPatch((j - .465, i - .413), .93, .826, boxstyle="round,pad=0,rounding_size=0.07",
                                        fc=background, lw=0))
            ax.text(j, i, label, ha="center", va="center", color=color, weight="bold", fontsize=10)
        ax.text(6, i, f"{values.count(True)} / 6", ha="center", va="center", weight="bold", size=12)
    left = fig.add_axes([.085, .137, .38, .239])
    right = fig.add_axes([.59, .137, .36, .239])
    fig.text(.055, .442, "64³ rigid vortex  /  endpoint errors", size=13, weight="bold")
    fig.text(.055, .407, "Error relative to limit  •  at or below zero passes", color=muted, size=10)
    fig.text(.55, .442, "32³ rigid vortex  /  early comparison", size=13, weight="bold")
    fig.text(.55, .407, "Error relative to Guide  •  lower is better", color=muted, size=10)
    x = np.arange(4)
    colors = {"Guide": "#14776A", "Slip": "#AA4A12", "Centered": "#3068BD", "Drift": "#6244AF"}
    complete = [name for name in colors if rows[name][-1] is not None]
    step = .77 / len(complete)
    for i, name in enumerate(complete):
        bars = left.bar(x + (i - (len(complete) - 1) / 2) * step, endpoint_margins(name),
                        width=step * .93, color=colors[name], label=name)
        if len(complete) == 2:
            left.bar_label(bars, fmt="%.1f", padding=2, color=ink, fontsize=9)
    for i, name in enumerate(("Slip", "Centered", "Drift")):
        change = 100 * (early[name] / early["Guide"] - 1)
        right.bar(x + (i - 1) * .233, change, width=.215, color=colors[name], label=name)
    for chart in (left, right):
        chart.legend(loc="upper right", ncol=4, fontsize=9, frameon=False, columnspacing=.9, handlelength=1.3)
        lo, hi = chart.get_ylim()
        chart.set_ylim(lo - .10 * (hi-lo), hi + .26 * (hi-lo))
        chart.set_xticks(x, LABELS, fontsize=9)
        chart.yaxis.set_major_formatter(PercentFormatter(100, decimals=0))
        chart.axhline(0, color=muted, lw=.75)
        chart.set_frame_on(False)
        chart.grid(axis="y", color=grid, lw=.8)
        chart.set_axisbelow(True)
        chart.tick_params(length=0, pad=5)
    outcome = ARCHIVE / BUILDS["Drift"] / "outcome.json"
    if outcome.exists() and read(outcome)["passed"] and all(rows["Drift"]):
        margin = -endpoint_margins("Drift")[0]
        note = (f"Drift passed all {read(outcome)['matrix_rows']} cases on regular fixed and rigid-rest grids. "
                f"Rigid vortex x momentum was {margin:.2f}% below its limit.")
    else:
        note = "Pending means no endpoint verdict in the archive. The 32³ diagnostics cannot pass a 64³ test."
    fig.text(.055, .046, note, color=muted, fontsize=10)
    fig.savefig(path, dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    draw(parser.parse_args().output)
