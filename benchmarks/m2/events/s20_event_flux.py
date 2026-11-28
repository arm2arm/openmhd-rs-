"""Enclose the signed and absolute ALE fluxes through a certified S20 contact."""

import hashlib
from fractions import Fraction as F
from functools import partial

from s20_area import weight_moments
from s20_contact_clock import Contact
from s20_face_flux import spatial_bounds
from s20_flux_interval import CHANNELS, Fields
from s20_reference import encode, need

KINDS = ("I_cent", "Jcent", "I_surface", "Jface", "Jsurf")
LABELS = tuple(k + "/" + n for k in KINDS for n in CHANNELS) + ("Jarea",)
LADDER = ((32, 8), (64, 12), (128, 16))


def weight(left, right):
    """Exact nonnegative integral of the quartic geometric factor."""
    need(-1 <= left <= right <= 1, "time slab inside the contact")
    return weight_moments(right)[0] - weight_moments(left)[0]


def emit(rows):
    """Signed hexadecimal endpoints share one binary exponent for the entire packet."""
    return [[format(lo, "x"), format(hi, "x")] for lo, hi in rows]


def decode(rows):
    return [(int(lo, 16), int(hi, 16)) for lo, hi in rows]


class Rule:
    def __init__(self, contact):
        self.path = contact
        self.a = contact.arithmetic
        self.field = Fields(self.a, contact.literal["field_parameters"])

    def slab(self, left, right, spatial_order):
        a = self.a
        t, vertices, centroid, e, d, inv = self.path.chart(left, right)
        phase = self.field.phases(centroid, t)

        def evaluate(x):
            return self.field.flux(x, t, d, e, self.path.velocity, phase)

        cent = evaluate(centroid)
        if spatial_order is None:
            # A single containing box gives a conservative supremum on either root strip.
            hull = [
                (min(v[j][0] for v in vertices), max(v[j][1] for v in vertices))
                for j in range(3)
            ]
            surface = evaluate(hull)
            absolute = list(map(a.abs, surface))
        else:
            surface, absolute = spatial_bounds(a, vertices, spatial_order, evaluate)
        entries = (*cent, *map(a.abs, cent), *surface, *map(a.abs, surface), *absolute)
        norm2 = a.fractions(a.sum(a.square(x) for x in d))
        norm = a.fraction_sqrt(norm2[0])[0], a.fraction_sqrt(norm2[1])[1]
        need(norm[0] > 0, "distinct generators during the contact")
        return [a.mul(inv, v) for v in (*entries, norm)]

    def integrate(self, bins, order, pool=None):
        """Sum independently enclosed positive-weight spacetime elements in each bin."""
        a = self.a
        total = [a.zero for _ in LABELS]
        intervals = []
        work = partial(enclose_bin, self, bins=bins, order=order)
        ordered_map = map if pool is None else pool.map
        for integral in ordered_map(work, range(bins)):
            intervals.append(emit(integral))
            total = [a.add(s, x) for s, x in zip(total, integral)]
        return {
            "bins": bins,
            "spatial_order": order,
            "time_subcells_per_bin": order,
            "intervals": intervals,
            "integrals": emit(total),
        }

    def root_bounds(self):
        a = self.a
        over_contact = self.slab(F(-1), F(1), None)
        return [a.mul(self.path.root_scale, a.abs(v))[1] for v in over_contact]


def enclose_bin(rule, i, bins, order):
    a = rule.a
    accumulated = [a.zero for _ in LABELS]
    for j in range(order):
        left = F(2 * (i * order + j), bins * order) - 1
        right = left + F(2, bins * order)
        step_weight = a.bounds(weight(left, right))
        rates = rule.slab(left, right, order)
        accumulated = [
            a.add(s, a.mul(step_weight, r)) for s, r in zip(accumulated, rates)
        ]
    return [a.mul(rule.path.time_scale, x) for x in accumulated]


def dispositions(common, root):
    zero = lambda q: q == (0, 0)
    issues = []
    result = {}
    for component in CHANNELS:
        bounds = {k: common[k + "/" + component] for k in KINDS}
        jsurf = bounds["Jsurf"]
        check_absolute = all(bounds[key][0] >= 0 for key in ("Jcent", "Jsurf", "Jface"))
        need(
            check_absolute
            and jsurf[1] >= bounds["Jface"][0]
            and bounds["Jface"][1] >= abs_min(bounds["I_surface"])
            and bounds["Jcent"][1] >= abs_min(bounds["I_cent"]),
            "noncancelling exposure inequalities",
        )
        widest = max(hi - lo for lo, hi in bounds.values())
        if jsurf[0] > 0:
            state = "positive"
            if widest * 10 > jsurf[0]:
                issues.append(
                    component + " reference wider than 10% of surface absolute exposure"
                )
        elif zero(jsurf):
            state = "certified_zero"
        else:
            state = "relative_unresolved"
            issues.append(
                component + " has no certified positive or exact-zero exposure"
            )
        # The normalization scales of the coupled initial catalog are supplied at the later comparison.
        result[component] = {
            "surface_exposure": state,
            "minimum_global_scale": format(10000 * widest, "x"),
        }
    for label in ("Jcent/mass", "Jsurf/mass", "Jarea"):
        lo, hi = common[label]
        if lo <= 0 or (hi - lo) * 1000 > lo or root[label] * 10000 > lo:
            issues.append(label + " positivity, width or root-strip budget")
    return result, issues


def abs_min(bounds):
    lo, hi = bounds
    return 0 if lo <= 0 <= hi else min(abs(lo), abs(hi))


def sha(document):
    return hashlib.sha256(encode(document)).hexdigest()


def compare_instantaneous_inputs(path, snapshot):
    """Join each separate point-in-time spatial result to this clock's unintegrated rate."""
    a = path.arithmetic
    rule = Rule(path)
    checks = 0
    fields = {
        "I_cent": "centroid_rate",
        "Jcent": "absolute_centroid_rate",
        "I_surface": "signed_surface_rate",
        "Jface": "absolute_net_surface_rate",
        "Jsurf": "surface_absolute_rate",
    }
    need(len(snapshot["records"]) == 3, "three physical snapshot references")
    for z, item in zip((F(-1, 2), F(0), F(1, 2)), snapshot["records"]):
        need(F(item["event_fraction"]) == (z + 1) / 2, "same contact-relative time")
        last = item["levels"][-1]
        need(last["order"] == 16, "registered finest spatial enclosure")
        factor = a.bounds(path.scale / path.dt * (1 - z * z) ** 2)
        actual = dict(zip(LABELS, [a.mul(factor, q) for q in rule.slab(z, z, 16)]))
        for kind, field in fields.items():
            table = item[field] if field in item else last[field]
            for channel in CHANNELS:
                a.intersection(
                    actual[kind + "/" + channel], a.bounds(*map(F, table[channel]))
                )
                checks += 1
        a.intersection(actual["Jarea"], a.bounds(*map(F, item["area"])))
        checks += 1
    return checks


def joined_integrals(literal, cert, area, mass, digits, pool=None):
    """Cross-check independently certified area and mass and retain both raw widths."""
    path = Contact(literal, cert, digits)
    need(
        area["payload_sha256"]
        == mass["payload_sha256"]
        == cert["payload_sha256"]
        == sha(literal)
        and mass["original_area_sha256"] == sha(area)
        and area["presence_certificate_sha256"] == sha(cert)
        and area["pair"] == mass["pair"] == cert["pair"]
        and area["image"] == mass["image"] == cert["image"],
        "original family input joins",
    )
    rule = Rule(path)
    a = rule.a
    root = dict(zip(LABELS, rule.root_bounds()))
    original = {
        "Jarea": area["area_time"],
        **{k + "/mass": mass["physical_mass_exchange"][k] for k in KINDS},
    }
    old = {n: a.bounds(*map(F, vals)) for n, vals in original.items()}
    levels = []
    common = None
    for bins, order in LADDER:
        level = rule.integrate(bins, order, pool)
        levels.append(level)
        row = dict(zip(LABELS, decode(level["integrals"])))
        common = (
            row
            if common is None
            else {n: a.intersection(common[n], row[n]) for n in LABELS}
        )
    measured = common.copy()
    for n, v in old.items():
        common[n] = a.intersection(common[n], v)
    # The mass oracle bounds these same strips. The older area oracle instead
    # bounds sensitivity to a changed radius, so keep our own strip bound for area.
    root_original = {k + "/mass": mass["root_neighborhood_bounds"][k] for k in KINDS}
    raw_root = dict(root)
    for n, value in root_original.items():
        root[n] = min(root[n], a.bounds(F(value))[1])
    scale, problems = dispositions(common, root)
    _, raw_problems = dispositions(measured, raw_root)
    return {
        "schema": "s20-space-time-surface-integrals-v1",
        "input_sha256": {
            k: sha(v)
            for k, v in (
                ("literal", literal),
                ("certificate", cert),
                ("area", area),
                ("mass", mass),
            )
        },
        "pair": cert["pair"],
        "image": cert["image"],
        "orientation": "outward from D to E",
        "event_ordinal": 0,
        "time_coordinate": "s = midpoint + radius*z, z in [-1,1]",
        "physical_dt": str(path.dt),
        "root_radius": list(map(str, path.radius)),
        "outer_intervals": path.outside(),
        "decimal_digits": digits,
        "binary_exponent": -a.bits,
        "labels": list(LABELS),
        "levels": levels,
        "direct_integrals": emit([measured[n] for n in LABELS]),
        "integrals": emit([common[n] for n in LABELS]),
        "direct_root_upper": [format(raw_root[n], "x") for n in LABELS],
        "root_upper": [format(root[n], "x") for n in LABELS],
        "cross_checks": list(old),
        "direct_relative_issues": raw_problems,
        "relative_issues": problems,
        "relative_reference_passed": not problems,
        "global_reference_status": "requires original fixed component scales",
        "reference_scales": scale,
    }


def reference(literal, cert, area, mass, pool=None):
    """Precision escalation addresses unresolved arithmetic, while retaining spatial/time limits."""
    attempts = []
    for digits in (80, 160, 320):
        try:
            result = joined_integrals(literal, cert, area, mass, digits, pool)
        except ArithmeticError as exc:
            attempts.append(
                {
                    "digits": digits,
                    "outcome": "unresolved_arithmetic",
                    "reason": str(exc),
                }
            )
            continue
        result["precision_history"] = [
            *attempts,
            {"digits": digits, "outcome": "integrals_enclosed"},
        ]
        return result
    raise ArithmeticError("EventReferenceUnresolved: " + str(attempts))
