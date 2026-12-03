"""Render the archived full-period C02 convergence and phase measurements."""

import argparse
import hashlib
import json
from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.ticker import PercentFormatter, ScalarFormatter


REPO = Path(__file__).resolve().parents[3]
REFERENCE = REPO / "tests/reference/m2c_oblique_wave"
RESIDUAL = REFERENCE / "c02-residual-correction-20261203"
OUTPUT = REPO / "docs/images/m2c_moving/fixed-wave-residual-correction.png"


def render(output):
    source_digests = {}

    def read(path):
        data = path.read_bytes()
        source_digests[str(path.relative_to(REPO))] = hashlib.sha256(data).hexdigest()
        return json.loads(data)

    original = read(REFERENCE / "c02-fixed-travelling-four-resolutions-20261203/verification.json")
    baseline = original["decision"]
    corrected = read(RESIDUAL / "regular-fixed-travelling-ladder/verification.json")["decision"]
    fit16 = read(RESIDUAL / "verification.json")
    fit32 = read(RESIDUAL / "ladder-n32/verification.json")
    fit64 = read(RESIDUAL / "harmonic-n64/verification.json")
    coarse8 = read(RESIDUAL / "coarse-n8-fixed-regular-rigid/verification.json")["reviewed"]
    coarse16 = read(RESIDUAL / "coarse-n16-regular/verification.json")["reviewed"]
    standing32 = read(RESIDUAL / "n32-fixed-standing-rigid-travelling/verification.json")["reviewed"]
    standing64 = read(RESIDUAL / "standing-n64/verification.json")
    standing = [
        coarse8["n8-regular-fixed-standing-128"]["B_L1_over_amplitude"],
        coarse16["n16-regular-fixed-standing-256"]["B_L1_over_amplitude"],
        standing32["n32-regular-fixed-standing-512"]["relative_magnetic_error"],
        standing64["relative_magnetic_error"],
    ]
    travelling = corrected["B_L1_over_amplitude"]
    expected = [fit16["field_error"], fit32["candidate"]["magnetic_error"],
                fit64["candidate"]["magnetic_error"]]
    if not corrected["passed"] or baseline["passed"] or travelling[1:] != expected:
        raise ValueError("The archived wave decisions and harmonic endpoints disagree")
    lag_before = [
        abs(fit16["baseline"]["magnetic"]["phase_radians"]),
        abs(fit32["baseline"]["result"]["phase_radians"]),
        abs(fit64["baseline"]["magnetic"]["phase_radians"]),
    ]
    lag_after = [
        abs(fit16["magnetic"]["phase_radians"]),
        abs(fit32["candidate"]["result"]["phase_radians"]),
        abs(fit64["candidate"]["magnetic"]["phase_radians"]),
    ]

    figure = Figure(figsize=(11.4, 5.25))
    FigureCanvasAgg(figure)
    error, phase = figure.subplots(1, 2, gridspec_kw={"width_ratios": [1.45, 1]})
    figure.subplots_adjust(left=.095, right=.965, top=.75, bottom=.18, wspace=.27)
    navy, neutral, teal, ochre, red = "#132b38", "#657888", "#007d78", "#a76712", "#b94028"
    title = "Oblique Alfvén waves on fixed 3D Voronoi meshes"
    figure.text(.095, .92, title, fontsize=23, color=navy, weight="bold")
    figure.text(.095, .845, r"Independent full-period measurements on Cartesian grids at cap $T/(16N)$",
                fontsize=12, color=neutral)

    for axis in (error, phase):
        axis.spines[["top", "right"]].set_visible(False)
        axis.spines[["left", "bottom"]].set_color("#bccbd2")
        axis.tick_params(color="#8294a0", labelcolor=navy)
        axis.grid(axis="y", color="#e2e9ed", linewidth=.8)
        axis.set_axisbelow(True)

    error.set_title("Magnetic field error", loc="left", color=navy, weight="bold", pad=10)
    error.set(xscale="log", yscale="log", xlim=(7, 75), ylim=(.011, .99),
              xlabel="Cells per axis", ylabel="Volume-weighted L1 / wave amplitude")
    error.set_xticks(corrected["resolutions"])
    error.xaxis.set_major_formatter(ScalarFormatter())
    error.set_yticks([.02, .04, .08, .16, .32, .64])
    error.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    error.minorticks_off()
    limit = original["finest_error_limit"]
    error.axhspan(.011, limit, color="#e8f4ef", zorder=0)
    error.axhline(limit, color="#558073", linestyle="--", linewidth=1)
    error.plot(baseline["resolutions"], baseline["B_L1_over_amplitude"], "o--",
               color=neutral, linewidth=1.6, markersize=5, label="Original travelling")
    error.plot(corrected["resolutions"], travelling, "o-", color=teal, linewidth=2,
               markersize=6, label="Residual correction · travelling")
    error.plot(corrected["resolutions"], standing, "s-", color=ochre, linewidth=2,
               markersize=6, label="Residual correction · standing")
    before64 = baseline["B_L1_over_amplitude"][-1]
    error.plot(64, before64, "o", color=red, markersize=7)
    error.annotate(f"{before64:.3%}", (64, before64), xytext=(-7, 17),
                   textcoords="offset points", ha="right", color=red, fontsize=9.5)
    error.annotate(f"{standing[-1]:.3%}", (64, standing[-1]), xytext=(-39, 3),
                   textcoords="offset points", ha="right", color=ochre, fontsize=9.5)
    error.annotate(f"{travelling[-1]:.3%}", (64, travelling[-1]), xytext=(-8, -14),
                   textcoords="offset points", ha="right", color=teal, fontsize=9.5, weight="bold")
    error.annotate(f"{limit:.0%} finest-grid limit", (8, .0141), color="#41665a", fontsize=9.5)
    error.legend(loc="upper right", framealpha=.96, facecolor="white", edgecolor="#dce6e9", fontsize=9)

    phase.set_title("Travelling-wave phase lag", loc="left", color=navy, weight="bold", pad=10)
    phase.set(ylim=(0, .37), ylabel="Absolute magnetic phase lag (radians)")
    for offset, heights, color, label in ((-.17, lag_before, neutral, "Original"),
                                          (.17, lag_after, teal, "Residual correction")):
        points = [index + offset for index in range(len(heights))]
        phase.bar(points, heights, width=.3, color=color, label=label)
        for point, height in zip(points, heights):
            phase.text(point, height + .008, f"{height:.3f}", ha="center", color=color, fontsize=9)
    phase.set_xticks([0, 1, 2], ["16³", "32³", "64³"])
    phase.legend(loc="upper right", frameon=False, fontsize=9)
    figure.text(.095, .05,
                f"The travelling-wave order over the three finest grids was {corrected['finest_three_order']:.2f} "
                f"with residual correction and {baseline['finest_three_order']:.2f} for the original profile.",
                fontsize=9.5, color=neutral)
    figure.savefig(output, dpi=180, facecolor="white", metadata={
        "Title": title, "Source": json.dumps(source_digests, sort_keys=True),
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path, default=OUTPUT)
    render(parser.parse_args().output)
