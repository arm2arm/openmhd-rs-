"""Replay one measured contact's exact bin sums, intersections and Gaussian residuals."""

import math
from fractions import Fraction as F

from review_face_flux import NAMES
from s20_reference import exact, need

KINDS = ("I_cent", "Jcent", "I_surface", "Jface", "Jsurf")
LABELS = tuple(k + "/" + n for k in KINDS for n in NAMES) + ("Jarea",)
LEVELS = ((32, 8), (64, 12), (128, 16))


def pair(words):
    lo, hi = (int(w, 16) for w in words)
    need(
        words == [format(lo, "x"), format(hi, "x")] and lo <= hi,
        "ordered canonical dyadic endpoints",
    )
    return lo, hi


def intersect(a, b):
    lo, hi = max(a[0], b[0]), min(a[1], b[1])
    need(lo <= hi, "disjoint independent enclosures")
    return lo, hi


def relative_limits(values, roots):
    scales = {}
    issues = []
    for name in NAMES:
        bins = {k: values[k + "/" + name] for k in KINDS}
        exposure = bins["Jsurf"]
        width = max(hi - lo for lo, hi in bins.values())
        for signed, absolute in (("I_cent", "Jcent"), ("I_surface", "Jface")):
            lo, hi = bins[signed]
            amin, amax = bins[absolute]
            need(
                amin >= 0 and amax >= max(lo, -hi, 0),
                "signed exposure bounded by its absolute integral",
            )
        need(
            exposure[0] >= 0 and exposure[1] >= bins["Jface"][0],
            "pointwise absolute exposure",
        )
        if exposure[0] > 0:
            state = "positive"
            if width * 10 > exposure[0]:
                issues.append(
                    name + " reference wider than 10% of surface absolute exposure"
                )
        elif exposure[1] == 0:
            state = "certified_zero"
        else:
            state = "relative_unresolved"
            issues.append(name + " has no certified positive or exact-zero exposure")
        scales[name] = {
            "surface_exposure": state,
            "minimum_global_scale": format(10000 * width, "x"),
        }
    special = {}
    for label in ("Jcent/mass", "Jsurf/mass", "Jarea"):
        lo, hi = values[label]
        if lo <= 0 or (hi - lo) * 1000 > lo or roots[label] * 10000 > lo:
            issues.append(label + " positivity, width or root-strip budget")
        if lo > 0:
            special[label] = (float(F(hi - lo, lo)), float(F(roots[label], lo)))
    return issues, scales, special


def verify_ledger(document, inputs, pins):
    r, g = document["reference"], document["comparison"]
    cert, literal, a, mass = (
        inputs[n] for n in ("certificate", "literal", "area", "mass")
    )
    need(
        set(document) == {"reference", "comparison"}
        and r["schema"] == "s20-space-time-surface-integrals-v1"
        and g["schema"] == "s20-gaussian-space-time-bin-comparison-v1"
        and r["input_sha256"]
        == {n: pins[n + ".json"] for n in ("literal", "certificate", "area", "mass")}
        and r["input_sha256"]["literal"]
        == cert["payload_sha256"]
        == a["payload_sha256"]
        == mass["payload_sha256"]
        and a["presence_certificate_sha256"] == pins["certificate.json"]
        and mass["original_area_sha256"] == pins["area.json"]
        and r["pair"] == g["pair"] == cert["pair"]
        and r["image"] == g["image"] == cert["image"]
        and r["event_ordinal"] == 0
        and r["orientation"] == "outward from D to E"
        and r["physical_dt"] == str(exact(literal["dt"]))
        and r["labels"] == g["labels"] == list(LABELS),
        "original path, time units and oriented physical channels",
    )
    digits = r["decimal_digits"]
    need(
        digits in (80, 160, 320)
        and r["binary_exponent"] == -4 * digits
        and [(p["digits"], p["outcome"]) for p in r["precision_history"]]
        == [(d, "unresolved_arithmetic") for d in (80, 160) if d < digits]
        + [(digits, "integrals_enclosed")],
        "registered dyadic precision",
    )
    unit = 1 << (4 * digits)
    qa, qb, _ = map(F, cert["predicate_coefficients"])
    mid = -qb / (2 * qa)
    lo, hi = map(F, r["root_radius"])
    outside = r["outer_intervals"]
    need(
        0 < lo <= hi
        and 0 < mid - hi <= mid - lo < mid < mid + lo <= mid + hi < 1
        and outside
        == {
            "provably_absent": [["0", str(mid - hi)], [str(mid + hi), "1"]],
            "birth": [str(mid - hi), str(mid - lo)],
            "death": [str(mid + lo), str(mid + hi)],
            "positive_width_lower": str(2 * lo),
        },
        "original event split",
    )
    for bounds, old in zip((outside["birth"], outside["death"]), cert["root_s_bounds"]):
        intersect(tuple(map(F, bounds)), tuple(map(F, old)))
    need(
        len(r["levels"]) == len(g["levels"]) == len(LEVELS),
        "three independent refinement levels",
    )
    common = None
    max_ratio = 0.0
    for measured, independent, (n, order) in zip(r["levels"], g["levels"], LEVELS):
        rows, samples = measured["intervals"], independent["integrals_by_bin"]
        need(
            measured["bins"] == independent["bins"] == len(rows) == len(samples) == n
            and measured["time_subcells_per_bin"]
            == measured["spatial_order"]
            == independent["space_time_gauss_order"]
            == order,
            "complete registered space/time ladder",
        )
        sums = [(0, 0)] * len(LABELS)
        gaps = dict.fromkeys(LABELS, 0.0)
        ratio = 0.0
        for bounds, words in zip(rows, samples):
            need(len(bounds) == len(words) == len(LABELS), "all channels in one bin")
            bands = list(map(pair, bounds))
            values = list(map(float.fromhex, words))
            need(
                all(
                    math.isfinite(v) and v.hex() == word
                    for v, word in zip(values, words)
                )
                and bands[-1][0] > 0,
                "original Gaussian words and positive area",
            )
            area = float(F(bands[-1][1], unit))
            allowance = (
                512
                * math.ulp(1.0)
                * max(1.0, *(abs(v) / area for v in values[:-1]))
                * area
            )
            for j, (name, v, (lower, upper)) in enumerate(zip(LABELS, values, bands)):
                sl, sh = sums[j]
                sums[j] = sl + lower, sh + upper
                q = F.from_float(v) * unit
                gap = float(max(0, lower - q, q - upper) / F(unit))
                gaps[name] = max(gaps[name], gap / area)
                ratio = max(ratio, gap / allowance)
                need(
                    gap <= allowance,
                    "Gaussian integral outside its original bin " + name,
                )
        need(
            list(map(pair, measured["integrals"])) == sums
            and independent["failed"] == []
            and independent["maximum_gap_per_area"] == gaps
            and independent["maximum_allowance_ratio"] == ratio,
            "exact bin sums and all recorded Gaussian discrepancies",
        )
        common = (
            sums if common is None else [intersect(u, v) for u, v in zip(common, sums)]
        )
        max_ratio = max(max_ratio, ratio)
    need(
        g["passed"] is True and list(map(pair, r["direct_integrals"])) == common,
        "three-level intersection",
    )
    old = {
        "Jarea": a["area_time"],
        **{k + "/mass": mass["physical_mass_exchange"][k] for k in KINDS},
    }
    need(r["cross_checks"] == list(old), "all six prior integrals")
    joined = dict(zip(LABELS, common))
    for lbl, (lower, upper) in old.items():
        joined[lbl] = intersect(
            joined[lbl], (math.floor(F(lower) * unit), math.ceil(F(upper) * unit))
        )
    need(
        list(map(pair, r["integrals"])) == list(joined.values()),
        "same joins with independent mass and area",
    )
    roots = [int(v, 16) for v in r["direct_root_upper"]]
    need(
        len(roots) == len(LABELS) and all(v >= 0 for v in roots),
        "absolute exposures in both root strips",
    )
    original_roots = dict(zip(LABELS, roots))
    joined_roots = original_roots.copy()
    for k in KINDS:
        lbl = k + "/mass"
        joined_roots[lbl] = min(
            original_roots[lbl],
            math.ceil(F(mass["root_neighborhood_bounds"][k]) * unit),
        )
    need(
        r["root_upper"] == [format(v, "x") for v in joined_roots.values()],
        "original independent mass root bounds",
    )
    raw_issues, _, _ = relative_limits(dict(zip(LABELS, common)), original_roots)
    issues, scales, budgets = relative_limits(joined, joined_roots)
    need(
        r["direct_relative_issues"] == raw_issues
        and r["relative_issues"] == issues == []
        and r["reference_scales"] == scales
        and r["relative_reference_passed"] is True
        and r["global_reference_status"] == "requires original fixed component scales",
        "recorded relative widths and separate global normalizations",
    )
    return {
        "maximum_gaussian_allowance_fraction": max_ratio,
        "precision_digits": digits,
        "budgets": budgets,
        "direct_relative_issues": raw_issues,
        "exposures": {n: s["surface_exposure"] for n, s in scales.items()},
    }
