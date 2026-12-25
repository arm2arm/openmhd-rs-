#!/usr/bin/env python3
"""Rebuild the published tables of the irregular-mesh studies from their stored results.

usage: irregular_tables.py TABLE   (names are in TABLES; run from any directory)
"""

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OPERATORS = ("cell_ls", "face_mean", "face_limited")
SHORT = dict(zip(OPERATORS, ("Cell LS", "Arithmetic", "Limited")))
FAMILIES = ("xy", "xyz")


def load(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def row(name, *cells):
    print("| " + " | ".join([name, *(c.replace("e-0", "e-").replace("-", "−") for c in cells)]) + " |")


def rounded_up(value):
    """An upper limit with three digits, never below the value."""
    scale = 10.0 ** (math.floor(math.log10(value)) - 2)
    return f"{math.ceil(value / scale) * scale:.2e}"


def arrow(a, b, form=".5f"):
    return f"{a:{form}} → {b:{form}}"


def pairs(name, new):
    """Magnetic error and divergence of the cubic curl and of one change to it."""
    for family in FAMILIES:
        for level in load(name)["families"][family]["levels"]:
            old, change = level["baseline"], level[new]
            row(family, f"{level['n']}³", arrow(old["normalized_l1"], change["normalized_l1"], ".2%"),
                *(arrow(old["rms"][k], change["rms"][k]) for k in OPERATORS))


def budget_change():
    for family in FAMILIES:
        data = load("irregular-divergence-budget/result.json")["families"][family]
        for k in OPERATORS:
            coarse, fine = (level["operators"][k]["raw"] for level in data["levels"])
            change = data["changes"][k]
            signed = change["signed"]
            row(family, SHORT[k], arrow(coarse, fine), *(f"{v:+.5f}" for v in (
                change["raw_change"], signed["analytic_power"], signed["error_power"], signed["interaction"])))


def budget_resolved():
    for family in FAMILIES:
        changes = load("irregular-divergence-budget/result.json")["families"][family]["changes"]
        for k in OPERATORS:
            part = changes[k]["resolved"]
            row(family, SHORT[k], *(f"{part[p]:+.5f}" for p in ("analytic", "gain", "orthogonal")),
                f"{changes[k]['fine_orthogonal_rms']:.5f}")


def curl_damping():
    for family in FAMILIES:
        damping = load("irregular-curl/review.json")["families"][family]["linear_damping"]
        row(family, *(f"{damping[k]['minimum_ms_difference']:.6f}" for k in OPERATORS[:2]))


def curl_growth():
    data = load("irregular-curl/review.json")["families"]
    for name, field in (("Analytic cell average", "analytic"), ("Original cubic", "baseline"),
                        ("Corrected cubic", "corrected")):
        growth = [data[f]["mean_square_growth"]["face_mean"][field] for f in FAMILIES]
        row(name, *(f"{g[part] / g['total']:.1%}" for part in ("transition", "beyond_coarse_nyquist")
                    for g in growth))


def caps(name, form):
    for family in FAMILIES:
        case = load(name)["families"][family]
        row(family, *(f"{case['witness']['rms'][k]:{form}} / {case['caps'][k]:{form}}" for k in OPERATORS))


def witness_error(name):
    for family in FAMILIES:
        case = load(name)["families"][family]
        row(family, *(f"{case[k]['physical_l1']:.11f}" for k in ("baseline", "witness")),
            f"{case['decision']['physical_change']:.3e}", f"{case['decision']['uncertainty_on_change']:.2e}")


def vertical():
    for family in FAMILIES:
        parts = load("irregular-nonlinear/review.json")["families"][family]["z_component"]
        row(family, "Original cubic", *(f"{parts['baseline'][k]:.0f}" for k in ("rms", "maximum")))
        row(family, "Witness", *(f"{parts['witness'][k]:.8f}" for k in ("rms", "maximum")))


def quartic_moments():
    coarse, fine = (load(f"irregular-quartic/n{n}.json") for n in (8, 16))

    def line(name, value):
        row(name, value(coarse), value(fine))

    def bound(name, stat, side, form):
        line(name, lambda d: f"{d['stats'][stat][side]:{form}}")

    line("Shared polygons", lambda d: f"{d['faces']:,}")
    line("Crossing periodic images", lambda d: f"{d['periodic_faces']:,}")
    line("Distinct lifted samples per polygon",
         lambda d: "{minimum:.0f}–{maximum:.0f}".format(**d["stats"]["samples"]))
    bound("Minimum normalized QR pivot ratio", "pivot_ratio", "minimum", ".4f")
    bound("Maximum triangular 1-norm condition number", "condition", "maximum", ".2f")
    bound("Minimum singular-value ratio", "singular_ratio", "minimum", ".4f")
    bound("Largest degree-four defect of cubic row", "original_quartic_defect", "maximum", ".3f")
    for name, stat in (("Largest defect through degree four after correction", "quartic_moment_error"),
                       ("Largest change in lower moments", "preservation"),
                       ("Largest normalized discrepancy under orientation reversal", "reversed_row"),
                       ("Largest normalized paired-exchange discrepancy", "paired_exchange")):
        line(name, lambda d: rounded_up(d["stats"][stat]["maximum"]))


def quartic_error():
    for family in FAMILIES:
        for level in load("irregular-quartic-fields/review.json")["families"][family]["levels"]:
            row(family, f"{level['n']}³", *(f"{level[k]['normalized_l1']:.4%}" for k in ("cubic", "quartic")),
                f"{level['physical_l1_change']:+.5e}", f"{level['uncertainty_on_change']:.2e}")


def quartic_divergence():
    for family in FAMILIES:
        for level in load("irregular-quartic-fields/review.json")["families"][family]["levels"]:
            row(family, f"{level['n']}³",
                *(arrow(level["cubic"]["rms"][k], level["quartic"]["rms"][k]) for k in OPERATORS))


def step_length():
    for family in FAMILIES:
        case = load("irregular-joint-trace/review.json")["families"][family]
        for k in OPERATORS[:2]:
            best = case["retrospective"][k]
            row(family, SHORT[k], f"{case['levels'][0]['baseline']['rms'][k]:.5f}",
                f"{best['min_fine_rms']:.5f}", f"{best['min_common_squared_increase']:.6f}")


def screened_regions():
    for family in FAMILIES:
        cases = load("irregular-screened/attribution.json")["families"][family]["n16"]
        for name, key in (("screened", "screened"), ("using reference", "axial_with_reference")):
            parts = [cases[key]["regions"][r] for r in ("nonzero", "adjacent", "other")]
            row(f"{family} {name}", *(f"{p['physical_l1_change']:+.6f}" for p in (*parts, cases[key]["total"])))


def components(study):
    for family, case in load(f"irregular-components/{study}.json").items():
        row(family, f"{case['vertical_rms']:.5f}", f"{case['vertical_max']:.5f}",
            arrow(case["full_relative_l1"], case["plane_relative_l1"], ".2%"),
            *(arrow(case["decomposition"][k]["full_rms"], case["decomposition"][k]["plane_rms"])
              for k in OPERATORS))


def bounds():
    studies = {f: load(f"irregular-bound/{f}.json")["levels"] for f in FAMILIES}
    for n, source in (("8", "original_cubic"), ("16", "original_cubic"), ("16", "analytic")):
        for family in FAMILIES:
            case = studies[family][n]["comparisons"][source]
            lower = [max(case[k][w]["relative_lower"] for w in ("direct", "dual")) for k in OPERATORS[:2]]
            lower.append(case["both_required_relative_lower"])
            # A lower bound may only be rounded down.
            row(f"{n}³", family, source.split("_")[-1].capitalize(),
                *(f"{math.floor(1e5 * v) / 1e3:.3f}%" for v in lower))


TABLES = {
    "budget-change": budget_change,
    "budget-resolved": budget_resolved,
    "curl": lambda: pairs("irregular-curl/review.json", "corrected"),
    "curl-damping": curl_damping,
    "curl-growth": curl_growth,
    "nonlinear-caps": lambda: caps("irregular-nonlinear/review.json", ".8f"),
    "nonlinear-error": lambda: witness_error("irregular-nonlinear/review.json"),
    "nonlinear-vertical": vertical,
    "feasibility-caps": lambda: caps("irregular-feasibility/review.json", ".8f"),
    "feasibility-error": lambda: witness_error("irregular-feasibility/review.json"),
    "quartic-moments": quartic_moments,
    "quartic-error": quartic_error,
    "quartic-divergence": quartic_divergence,
    "joint": lambda: pairs("irregular-joint-trace/review.json", "corrected"),
    "joint-step": step_length,
    "screened": lambda: pairs("irregular-screened/audit.json", "corrected"),
    "screened-regions": screened_regions,
    "components-linear": lambda: components("feasibility"),
    "components-all": lambda: components("nonlinear"),
    "bounds": bounds,
}

if __name__ == "__main__":
    TABLES[sys.argv[1]]()
