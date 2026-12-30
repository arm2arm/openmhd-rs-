"""Reduce both serial records in a separate REANA job."""

import json
import math
from pathlib import Path


def distance(x, y):
    return math.hypot(*(math.remainder(a - b, 50.0) for a, b in zip(x, y)))


def relative(a, b):
    return abs(a - b) / max(abs(a), abs(b)) if a or b else 0.0


def read(case):
    lines = Path(case + ".txt").read_text().splitlines()

    def records(kind):
        return [json.loads(s[len(kind) + 1:]) for s in lines if s.startswith(kind + " ")]

    boxes = records("BOX")
    holes = records("HOLE")
    [aperture] = records("APERTURE")
    [table] = records("GAP")
    t0 = records("SYM")[:2]
    first = [49.21875] * 3
    d0 = [distance(site, first) for site in
          ([6.46875, 2.34375, 2.34375], [6.859375, 1.5625, 1.171875])]
    if [h["step"] for h in holes] != [1, 2, 3] or len(boxes) != 4:
        raise ValueError("incomplete replay")
    if t0[0]["unequal"] != [0, 0, 0, 0] or t0[1]["unequal"] != [2, 0, 0, 0]:
        raise ValueError("unexpected broken translation links")
    if max(*d0, table["displaced_dark"]["distance"]) >= aperture["radius"]:
        raise ValueError("outside anchor aperture")
    if table["first_five"][0]["id"] != aperture["chosen"]:
        raise ValueError("wrong ranked minimum")
    if aperture["site"] != holes[0]["state"][3:6]:
        raise ValueError("different selected and inserted positions")
    total = boxes[0]["inventory"][0]
    momentum = boxes[0]["momentum"]
    positions = [h["state"][3:6] for h in holes]
    steps = []
    for h, b in zip(holes, boxes[1:]):
        if not (h["state"][2] == 0.0101 and h["total"][0] == 0.002):
            raise ValueError("assembly or activation")
        rate = min(h["sample"][4:6])
        dm = rate * b["budget"][0] / (1.3271244e30 / 6.67430e-11 / 0.678)
        gained, heat = h["last"][1:3]
        expected = 0.005 * gained * 299792.458**2
        if h["step"] > 1 and not (gained > 0 and heat > 0):
            raise ValueError("no active transfer")
        if relative(gained, dm) > 1e-11 or relative(heat, expected) > 1e-11:
            raise ValueError("rate or heat law")
        mass = b["inventory"][0] + b["inventory"][2] + h["state"][0]
        steps.append({
            "a": b["a"], "position": h["state"][3:6],
            "displacement_from_seed": distance(positions[0], h["state"][3:6]),
            "host_stars": h["sample"][0], "sink_mass": h["state"][0],
            "seeded": h["last"][0], "accreted": gained, "heat": heat,
            "rate_relative_error": relative(gained, dm),
            "heat_relative_error": relative(heat, expected),
            "mass_relative_drift": abs(mass / total - 1),
            "momentum_relative_drift": math.dist(momentum, b["momentum"]) / math.hypot(*momentum),
        })
    return {
        "aperture": aperture, "initial_anchor_distances": d0, "table": table,
        "separated": table["gap_over_abs_winner"] > 1e-8,
        "steps": steps, "accreted": holes[-1]["total"][1], "heat": holes[-1]["total"][2],
    }


def compare():
    shared = read("shared1")
    mixed = read("mixed1")
    result = {
        "shared": shared,
        "mixed": mixed,
        "same_site_id": shared["aperture"]["chosen"] == mixed["aperture"]["chosen"],
        "both_separated": shared["separated"] and mixed["separated"],
        "separations": [distance(x["position"], y["position"])
                        for x, y in zip(shared["steps"], mixed["steps"])],
        "relative_heat_difference": relative(shared["heat"], mixed["heat"]),
        "relative_accretion_difference": relative(shared["accreted"], mixed["accreted"]),
    }
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    compare()
