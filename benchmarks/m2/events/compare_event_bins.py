"""Compare a sampled analytic DE face to independent spacetime integrals in matching bins."""

import argparse
import gzip
import json
import math
from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction as F
from pathlib import Path

from clip_exchange_window import integrate
from review_event_initial import inspect as inspect_initial
from review_exchange_path import (
    GRID,
    MACRO_MODE,
    NAMES,
    original_bodies,
    require,
    sha,
    verify,
    word_number,
)

FLUXES = ("sweep", *NAMES[1:])
CHANNELS = (*FLUXES, "area")
KINDS = ("I_cent", "Jcent", "I_surface", "Jface", "Jsurf")
LABELS = tuple(f"{kind}/{channel}" for kind in KINDS for channel in FLUXES) + ("Jarea",)
ZERO = (0, 0)


def add(a, b):
    return a[0] + b[0], a[1] + b[1]


def difference(a, b):
    return a[0] - b[1], a[1] - b[0]


def magnitude(band):
    lo, hi = band
    return max(0, lo, -hi), max(abs(lo), abs(hi))


def outward(band, multiplier):
    return math.floor(band[0] * multiplier), math.ceil(band[1] * multiplier)


def hex_band(pair):
    return [format(value, "x") for value in pair]


def decode_band(words):
    require(isinstance(words, list) and len(words) == 2, "two reference endpoints")
    band = tuple(int(word, 16) for word in words)
    require(hex_band(band) == words and band[0] <= band[1], "ordered canonical reference endpoints")
    return band


def event_boundaries(dt, coefficients, radius, bins):
    a, b, c = map(F, coefficients)
    require(a > 0 and dt > 0 and bins >= 1, "positive clock and curvature")
    middle = -b / (2 * a)
    rlo, rhi = map(F, radius)
    require(0 < rlo <= rhi and rlo**2 <= middle**2 - c / a <= rhi**2, "enclosed algebraic radius")
    boundaries = [(F(0), F(0))]
    for i in range(bins + 1):
        z = F(2 * i, bins) - 1
        boundaries.append(tuple(sorted(dt * (middle + z * r) for r in (rlo, rhi))))
    boundaries.append((dt, dt))
    require(all(x[1] < y[0] for x, y in zip(boundaries, boundaries[1:])), "separate physical bins")
    width = boundaries[-2][0] - boundaries[1][1]
    for lo, hi in (boundaries[1], boundaries[-2]):
        require(hi - lo <= min(dt / 10**10, width / 10**8), "event-relative root width")
    return boundaries


def clipped_moments(start, end, left, right, bin_left, bin_right):
    """Enclose integrals over a normalized step for all admissible bin endpoints."""
    start, end = F(start), F(end)
    require(
        start < end and bin_left[0] <= bin_left[1] <= bin_right[0] <= bin_right[1], "ordered bin"
    )

    def part(low, high):
        a = max(start, low)
        b = min(end, high)
        if b <= a:
            return F(0), F(0)
        return integrate(left, right, 1, (a - start) / (end - start), (b - start) / (end - start))

    signed, absolute = part(bin_left[1], bin_right[0])
    ls, la = part(*bin_left)
    rs, ra = part(*bin_right)
    strip_signed, strip_absolute = ls + rs, la + ra
    return (
        (
            signed + (strip_signed - strip_absolute) / 2,
            signed + (strip_signed + strip_absolute) / 2,
        ),
        (absolute, absolute + strip_absolute),
    )


@dataclass
class Dose:
    signed: tuple = ZERO
    absolute: tuple = ZERO
    tag_signed: tuple = ZERO
    tag_absolute: tuple = ZERO
    clock: int = 0

    def advance(self, start, end, h, left, right, low, high, unit):
        signed, absolute = clipped_moments(start, end, left, right, low, high)
        tag = end - start
        self.signed = add(self.signed, outward(signed, unit * h))
        self.absolute = add(self.absolute, outward(absolute, unit * h))
        self.tag_signed = add(self.tag_signed, outward(signed, unit * tag))
        self.tag_absolute = add(self.tag_absolute, outward(absolute, unit * tag))
        self.clock += math.ceil(absolute[1] * abs(h - tag) * unit)

    def encoded(self):
        return {
            key: hex_band(getattr(self, key))
            for key in ("signed", "absolute", "tag_signed", "tag_absolute")
        } | {"clock_upper": format(self.clock, "x")}


def native_steps(raw, duration, grid=GRID):
    """Read the original stage values after their geometry, flux and clock replay."""
    speed = None
    previous = current = None
    for line in raw.splitlines():
        fields = line.decode("ascii").split()
        if fields[0] == "FACE":
            speed = int(fields[1]), word_number(fields[-1])
        elif fields[0] == "STAGE":
            tick = int(fields[1])
            values = tuple(map(word_number, fields[6:]))
            require(
                (fields[5] == "1") == (speed is not None) and len(values) == len(NAMES),
                "face/speed association",
            )
            if speed is None:
                sweep = F(0)
            else:
                require(speed[0] == tick and values[0] > 0, "same positive geometric stage")
                sweep = values[0] * speed[1]
            speed = None
            current = tick, (sweep, *values[1:], values[0])
            if previous is None:
                require(tick == 0, "initial native knot")
                previous, current = current, None
        elif fields[0] == "STEP":
            require(
                previous is not None
                and current is not None
                and (int(fields[1]), int(fields[2])) == (previous[0], current[0]),
                "complete native stage pair",
            )
            yield (
                F(previous[0], grid) * duration,
                F(current[0], grid) * duration,
                word_number(fields[3]),
                previous[1],
                current[1],
            )
            previous, current = current, None
    require(
        previous is not None and previous[0] == grid and current is None and speed is None,
        "full native macro interval",
    )


def project(segments, boundaries, channels, unit):
    """Project committed Heun densities and exact-tag densities on every reference bin."""
    require(
        unit > 0
        and channels
        and len(boundaries) >= 2
        and boundaries[0][0] == boundaries[0][1]
        and boundaries[-1][0] == boundaries[-1][1]
        and all(lo <= hi for lo, hi in boundaries)
        and all(x[1] < y[0] for x, y in zip(boundaries, boundaries[1:])),
        "ordered physical boundaries",
    )
    rows = [[Dose() for _ in channels] for _ in boundaries[1:]]
    upper = [edge[1] for edge in boundaries[1:]]
    last = boundaries[0][0]
    for start, end, h, old, new in segments:
        require(
            start == last and start < end and h > 0 and len(old) == len(new) == len(channels),
            "continuous native clock",
        )
        last = end
        if not (any(old) or any(new)):
            continue
        first = bisect_right(upper, start)
        for i in range(first, len(rows)):
            low, high = boundaries[i : i + 2]
            if low[0] >= end:
                break
            for dose, left, right in zip(rows[i], old, new):
                if left or right:
                    dose.advance(start, end, h, left, right, low, high, unit)
    require(last == boundaries[-1][1], "complete projection domain")
    return rows


def frozen_scales(literal, raw, initial_review, literal_hash):
    measured = inspect_initial(literal, raw)
    require(
        initial_review["measurements"] == measured
        and initial_review["origins"]["literal"] == literal_hash
        and initial_review["origins"]["stdout"] == sha(raw),
        "matching reviewed initial catalog",
    )
    volume = math.prod(map(word_number, literal["width"]))
    require(volume == 1 and measured["cells"] == 69, "original unit periodic volume")
    words = raw.splitlines()[1].decode("ascii").split()
    _, dt, _, bscale, *gas = map(word_number, words[1:])
    require(
        dt == word_number(literal["dt"])
        and len(gas) == 5
        and all(x > 0 for x in (dt, bscale, *gas)),
        "fixed positive scales",
    )
    return dict(zip(CHANNELS, (volume, *gas, *(volume * bscale for _ in range(3)), dt)))


def reference_rows(document, cert, hashes, duration):
    r, gaussian = document["reference"], document["comparison"]
    require(
        r["schema"] == "s20-space-time-surface-integrals-v1"
        and r["orientation"] == "outward from D to E"
        and r["event_ordinal"] == 0
        and r["pair"] == gaussian["pair"] == cert["pair"]
        and r["image"] == gaussian["image"] == cert["image"]
        and r["time_coordinate"] == "s = midpoint + radius*z, z in [-1,1]"
        and F(r["physical_dt"]) == duration
        and r["input_sha256"] == hashes
        and r["relative_reference_passed"] is True
        and r["relative_issues"] == []
        and gaussian["passed"] is True
        and r["labels"] == gaussian["labels"] == list(LABELS),
        "verified space/time reference identity",
    )
    digits = r["decimal_digits"]
    require(
        digits in (80, 160, 320)
        and r["binary_exponent"] == -4 * digits
        and [(j["bins"], j["spatial_order"], j["time_subcells_per_bin"]) for j in r["levels"]]
        == [(32, 8, 8), (64, 12, 12), (128, 16, 16)],
        "registered precision and space/time ladder",
    )
    unit = 1 << (4 * digits)
    finest = r["levels"][-1]
    bands = [[decode_band(words) for words in raw] for raw in finest["intervals"]]
    require(
        len(bands) == 128
        and all(len(b) == len(LABELS) for b in bands)
        and len(r["integrals"]) == len(r["root_upper"]) == len(LABELS),
        "complete binned channels",
    )
    totals = list(map(decode_band, finest["integrals"]))
    require(
        totals == [(sum(v[0] for v in col), sum(v[1] for v in col)) for col in zip(*bands)],
        "original independent per-bin integrals",
    )
    common = dict(zip(LABELS, map(decode_band, r["integrals"])))
    require(
        all(
            lo <= common[name][0] <= common[name][1] <= hi for name, (lo, hi) in zip(LABELS, totals)
        ),
        "joint reference lies in the finest total",
    )
    root = dict(zip(LABELS, (int(v, 16) for v in r["root_upper"])))
    require(all(v >= 0 for v in root.values()), "nonnegative reference root contributions")
    boundaries = event_boundaries(
        duration, cert["predicate_coefficients"], r["root_radius"], len(bands)
    )
    outside = r["outer_intervals"]
    require(
        outside["birth"] == [str(q / duration) for q in boundaries[1]]
        and outside["death"] == [str(q / duration) for q in boundaries[-2]]
        and outside["provably_absent"] == [["0", outside["birth"][0]], [outside["death"][1], "1"]]
        and cert["absent_outside"] is True,
        "certified zero outer intervals",
    )
    absent = [ZERO] * len(LABELS)
    return (
        unit,
        boundaries,
        [dict(zip(LABELS, row)) for row in [absent, *bands, absent]],
        common,
        root,
    )


def summarize_channel(channel, doses, reference, common, roots, unit, scale):
    """Sum absolute residuals by bin, retaining a lower and an outward upper bound."""
    require(
        len(doses) == len(reference) >= 3 and scale > 0 and unit > 0,
        "matching complete channel bins and scale",
    )
    area = channel == "area"
    surface, centroid, abs_cent, abs_face = (
        ("Jarea",) * 4
        if area
        else tuple(k + "/" + channel for k in ("I_surface", "I_cent", "Jcent", "Jface"))
    )
    exposure = "Jarea" if area else "Jsurf/" + channel
    families = ("Jarea",) if area else tuple(k + "/" + channel for k in KINDS)
    sums = dict.fromkeys(
        (
            "surface_signed",
            "centroid_signed",
            "centroid_absolute",
            "surface_net_absolute",
            "spatial_signed",
            "spatial_net_absolute",
            "surface_cancellation",
        ),
        ZERO,
    )
    total, inner, clock, inner_clock = ZERO, ZERO, 0, 0
    rows = []
    for i, (dose, ref) in enumerate(zip(doses, reference)):
        diffs = {
            "surface_signed": difference(dose.signed, ref[surface]),
            "centroid_signed": difference(dose.signed, ref[centroid]),
            "centroid_absolute": difference(dose.absolute, ref[abs_cent]),
            "surface_net_absolute": difference(dose.absolute, ref[abs_face]),
            "spatial_signed": ZERO if area else difference(ref[surface], ref[centroid]),
            "spatial_net_absolute": ZERO if area else difference(ref[abs_face], ref[abs_cent]),
            "surface_cancellation": ZERO if area else difference(ref[exposure], ref[abs_face]),
        }
        for key, band in diffs.items():
            sums[key] = add(sums[key], magnitude(band))
        total = add(total, dose.absolute)
        clock += dose.clock
        if 0 < i < len(doses) - 1:
            inner = add(inner, dose.absolute)
            inner_clock += dose.clock
        rows.append(
            dict(
                candidate=dose.encoded(),
                reference={key: hex_band(ref[key]) for key in families},
                differences={key: hex_band(b) for key, b in diffs.items()},
            )
        )
    fixed = unit * scale
    gas_norms = {
        k: [
            str(F(lo) / fixed),
            str(
                F(
                    hi
                    + (
                        clock
                        if k
                        in (
                            "surface_signed",
                            "centroid_signed",
                            "centroid_absolute",
                            "surface_net_absolute",
                        )
                        else 0
                    )
                )
                / fixed
            ),
        ]
        for k, (lo, hi) in sums.items()
    }
    jlo, jhi = common[exposure]
    require(0 <= jlo <= jhi, "nonnegative surface absolute exposure")
    reference_width = max(common[key][1] - common[key][0] for key in families)
    # This sum is also retained because the benchmark norm forbids cancellation in time.
    bin_width = max(sum(row[key][1] - row[key][0] for row in reference) for key in families)
    state = "positive" if jlo > 0 else ("exact_zero" if jhi == 0 else "unresolved")
    reference_ok = reference_width <= F(1, 10000) * fixed
    if state == "positive":
        reference_ok = reference_ok and reference_width * 10 <= jlo
    else:
        reference_ok = reference_ok and state == "exact_zero"
    exposure_ok = state != "exact_zero" or total[1] + clock <= F(1, 1000) * fixed
    if state == "exact_zero":
        require(common[exposure] == ZERO, "exact zero oracle")
    absolute_ok = F(gas_norms["surface_signed"][1]) <= F(1, 1000)
    positive = {}
    if area or channel == "mass":
        for key in ("Jarea",) if area else ("Jcent/mass", "Jsurf/mass"):
            low, high = common[key]
            require(low > 0, "mandatory positive area and mass reference")
            ok = (high - low) * 1000 <= low and roots[key] * 10000 <= low
            positive[key] = dict(
                relative_reference_width=str(F(high - low, low)),
                relative_root_upper=str(F(roots[key], low)),
                passed=ok,
            )
            if key != "Jsurf/mass":
                for name, band, error in (("inside", inner, inner_clock), ("whole", total, clock)):
                    upper = F(magnitude(difference(band, (low, high)))[1] + error, low)
                    positive[key][name + "_relative_error_upper"] = str(upper)
                    positive[key]["passed"] = positive[key]["passed"] and upper <= F(1, 100)
    return {
        "fixed_scale": str(scale),
        "exposure_status": state,
        "reference_width": format(reference_width, "x"),
        "sum_bin_width_upper": format(bin_width, "x"),
        "reference_width_passed": reference_ok,
        "sum_absolute_errors_over_fixed_scale": gas_norms,
        "reference_totals": {key: hex_band(common[key]) for key in families},
        "clock_rounding_upper": format(clock, "x"),
        "positive_transient": positive,
        "outside_absolute": hex_band(add(doses[0].absolute, doses[-1].absolute)),
        "fixed_scale_surface_passed": absolute_ok,
        "zero_exposure_passed": exposure_ok,
        "passed": reference_ok
        and exposure_ok
        and absolute_ok
        and all(v["passed"] for v in positive.values()),
    }, rows


def verify_single_macro_replay(raw, baseline):
    """The original finest branch and the single-macro control must perform identical exchanges."""
    old_header, old_body = baseline.split(b"\n", 1)
    partition, span, new_header, new_body = raw.split(b"\n", 3)
    before, after = old_header.split(), new_header.split()
    require(
        partition.split()[:2] == [b"PARTITION", b"1"]
        and span.startswith(b"MACRO 0 ")
        and len(before) == len(after) == 10
        and before[0] == after[0] == b"CLOCK"
        and before[4] == b"2"
        and after[4] == b"3"
        and before[:4] == after[:4]
        and before[5:] == after[5:]
        and old_body == new_body,
        "single-macro replay of every finest original stage, step, face and integral",
    )


def compare(folder):
    pins = json.loads((folder / "origins.json").read_bytes())
    tracked = {}
    for name in (
        "native.gz",
        "native-review.json",
        "initial.gz",
        "initial-review.json",
        "spacetime.json.gz",
    ):
        tracked[name] = (folder / name).read_bytes()
        require(sha(tracked[name]) == pins["inputs"][name], "original verified input " + name)
    literal, cert, _, _, parent_hashes = original_bodies(folder)
    require(
        all(pins["inputs"][k + ".json"] == val for k, val in parent_hashes.items()),
        "matching original face inputs",
    )
    duration = word_number(literal["dt"])
    raw = gzip.decompress(tracked["native.gz"])
    candidate = json.loads(tracked["native-review.json"])
    macro = pins.get("macro_count")
    require(
        candidate == verify(folder, raw, pins["level"], pins["branch"], macro),
        "complete independent native replay",
    )
    initial = json.loads(tracked["initial-review.json"])
    require(
        initial["origins"]["candidate"] == pins["initial_uuid"]
        and pins["native_uuid"] != pins["initial_uuid"],
        "same actual initial workflow",
    )
    scales = frozen_scales(
        literal, gzip.decompress(tracked["initial.gz"]), initial, parent_hashes["literal"]
    )
    reference = json.loads(gzip.decompress(tracked["spacetime.json.gz"]))
    unit, boundaries, reference_bins, common, roots = reference_rows(
        reference, cert, parent_hashes, duration
    )
    grid = GRID
    if macro is not None:
        base = {}
        for n in ("baseline.gz", "baseline-review.json"):
            base[n] = (folder / n).read_bytes()
            require(sha(base[n]) == pins["inputs"][n], "original finest input " + n)
        old = gzip.decompress(base["baseline.gz"])
        require(
            json.loads(base["baseline-review.json"]) == verify(folder, old, 10, "contact-refined")
            and len(
                {
                    pins[k]
                    for k in (
                        "native_uuid",
                        "native_review_uuid",
                        "baseline_uuid",
                        "baseline_review_uuid",
                    )
                }
            )
            == 4,
            "verified finest original single-macro workflow",
        )
        if macro == 1:
            verify_single_macro_replay(raw, old)
        grid = candidate["macro_partition"]["grid"]
    doses = project(native_steps(raw, duration, grid), boundaries, CHANNELS, unit)
    channels = {}
    records = [
        {
            "physical_left": list(map(str, left)),
            "physical_right": list(map(str, right)),
            "channels": {},
        }
        for left, right in zip(boundaries, boundaries[1:])
    ]
    for i, name in enumerate(CHANNELS):
        channels[name], entries = summarize_channel(
            name, [row[i] for row in doses], reference_bins, common, roots, unit, scales[name]
        )
        for row, entry in zip(records, entries):
            row["channels"][name] = entry
    return dict(
        schema="m2c-prescribed-macro-spacetime-bins-v1"
        if macro is not None
        else "m2c-analytic-exchange-spacetime-bins-v1",
        **({"macro_partition": candidate["macro_partition"]} if macro is not None else {}),
        origins=pins,
        level=candidate["level"],
        branch=candidate["branch"],
        face=dict(owners=cert["pair"], image=cert["image"], event=0),
        binary_exponent=-(unit.bit_length() - 1),
        candidate_surface_absolute="NotDefinedForNetFaceRule",
        geometry_sweep="recorded area times oriented centroid normal speed",
        bins=records,
        channels=channels,
        positive_stages=candidate["positive_stages"],
        whole_macro_area_mass_passed=candidate["passed"],
        passed=candidate["passed"]
        and candidate["positive_stages"] > 0
        and all(c["passed"] for c in channels.values()),
    )


def trend(coarse, fine):
    lo, hi = map(F, coarse)
    flo, fhi = map(F, fine)
    require(0 <= lo <= hi and 0 <= flo <= fhi, "ordered nonnegative normalized errors")
    if fhi < lo:
        return "decreased"
    if flo > hi:
        return "increased"
    if flo == fhi == lo == hi:
        return "unchanged"
    return "overlapping_bounds"


def ladder(reports, *, macro=False):
    require(
        [r["level"] for r in reports] == ([10, 10, 10] if macro else [8, 9, 10]),
        "three ordered levels",
    )
    if macro:
        require(
            [r["origins"]["macro_count"] for r in reports] == [1, 2, 4],
            "three ordered physical macro counts",
        )
    original = reports[0]
    reference_inputs = set(original["origins"]["inputs"]) - {"native.gz", "native-review.json"}
    require(
        reference_inputs
        == (
            {
                "literal.json",
                "certificate.json",
                "area.json",
                "mass.json",
                "initial.gz",
                "initial-review.json",
                "spacetime.json.gz",
            }
            | ({"baseline.gz", "baseline-review.json"} if macro else set())
        ),
        "original reference inventory",
    )
    independent = {"native_uuid", "native_review_uuid", "level", "inputs"}
    if macro:
        independent.add("macro_count")
    same = {k: v for k, v in original["origins"].items() if k not in independent}
    grid = [(row["physical_left"], row["physical_right"]) for row in original["bins"]]
    if macro:
        ids = [r["origins"][k] for r in reports for k in ("native_uuid", "native_review_uuid")]
        ids += [original["origins"][k] for k in ("baseline_uuid", "baseline_review_uuid")]
        require(len(set(ids)) == 8, "distinct native, review and historical baseline identities")
    require(
        len(grid) == 130
        and len({r["origins"]["native_uuid"] for r in reports}) == 3
        and len({r["origins"]["native_review_uuid"] for r in reports}) == 3,
        "distinct complete native and review workflows",
    )
    per_level = []
    inside = []
    for result in reports:
        p = result["origins"]
        schema = (
            "m2c-prescribed-macro-spacetime-bins-v1"
            if macro
            else "m2c-analytic-exchange-spacetime-bins-v1"
        )
        require(
            result["schema"] == original["schema"] == schema
            and result["branch"] == p["branch"] == (MACRO_MODE if macro else "contact-refined")
            and p["level"] == result["level"]
            and result["face"] == original["face"]
            and {k: v for k, v in p.items() if k not in independent} == same
            and set(p["inputs"]) == set(original["origins"]["inputs"])
            and all(p["inputs"][k] == original["origins"]["inputs"][k] for k in reference_inputs)
            and [(row["physical_left"], row["physical_right"]) for row in result["bins"]] == grid,
            "same physical bins, input bytes and source across levels",
        )
        if macro:
            partition = result["macro_partition"]
            count = p["macro_count"]
            ticks = partition["positive_ticks"]
            require(
                partition["count"] == count
                and partition["grid"] == GRID * count
                and partition["spans"] == [[j * GRID, (j + 1) * GRID, 20] for j in range(count)]
                and ticks == sorted(set(ticks))
                and len(ticks) == result["positive_stages"]
                and all(type(k) is int and 0 < k < partition["grid"] for k in ticks),
                "registered local clocks and positive physical samples",
            )
            inside.append({F(k, partition["grid"]) for k in ticks})
        norms = {}
        for name in CHANNELS:
            c = result["channels"][name]
            require(
                c["fixed_scale"] == original["channels"][name]["fixed_scale"], "same initial scale"
            )
            norms[name] = list(map(F, c["sum_absolute_errors_over_fixed_scale"]["surface_signed"]))
        gas_field = [max(norms[k][j] for k in NAMES[1:]) for j in range(2)]
        per_level.append(
            dict(
                level=result["level"],
                **({"macro_count": p["macro_count"]} if macro else {}),
                positive_stages=result["positive_stages"],
                largest_physical_surface_error=list(map(str, gas_field)),
                component_surface_errors={k: list(map(str, v)) for k, v in norms.items()},
                fixed_scale_and_transient_passed=result["passed"],
            )
        )
    changes = [
        trend(a["largest_physical_surface_error"], b["largest_physical_surface_error"])
        for a, b in zip(per_level, per_level[1:])
    ]
    if macro:
        nested = [inside[0] < inside[1], inside[1] < inside[2]]
        return {
            "schema": "m2c-prescribed-macro-time-refinement-v1",
            "face": original["face"],
            "levels": per_level,
            "physical_surface_trend": changes,
            "additional_positive_samples": nested,
            "macro_time_refinement_passed": all(r["passed"] is True for r in reports)
            and all(inside) and all(nested) and changes == ["decreased", "decreased"],
            "baseline_uuid": original["origins"]["baseline_uuid"],
            "native_workflows": [r["origins"]["native_uuid"] for r in reports],
            "initial_uuid": original["origins"]["initial_uuid"],
            "spacetime_uuid": original["origins"]["spacetime_uuid"],
        }
    return dict(
        schema="m2c-analytic-exchange-fixed-macro-refinement-v1",
        face=original["face"],
        levels=per_level,
        physical_surface_trend=changes,
        fixed_macro_comparison_passed=all(r["positive_stages"] > 0 for r in reports)
        and reports[-1]["passed"] is True
        and changes == ["decreased", "decreased"],
        time_refinement="nested native integration steps on one prescribed macro path",
        native_workflows=[r["origins"]["native_uuid"] for r in reports],
        initial_uuid=original["origins"]["initial_uuid"],
        spacetime_uuid=original["origins"]["spacetime_uuid"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    case = commands.add_parser("case")
    case.add_argument("folder", type=Path)
    case.add_argument("output", type=Path)
    refinement = commands.add_parser("ladder")
    refinement.add_argument("--macro-parts", action="store_true")
    refinement.add_argument("cases", nargs=3, type=Path)
    refinement.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "case":
        data = (
            json.dumps(
                compare(args.folder), sort_keys=True, separators=(",", ":"), allow_nan=False
            ).encode()
            + b"\n"
        )
        args.output.write_bytes(gzip.compress(data, mtime=0))
    else:
        reports = [json.loads(gzip.decompress(p.read_bytes())) for p in args.cases]
        result = ladder(reports, macro=args.macro_parts)
        result["input_sha256"] = [sha(p.read_bytes()) for p in args.cases]
        args.output.write_text(json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n")
