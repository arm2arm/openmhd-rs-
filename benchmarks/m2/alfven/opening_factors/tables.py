#!/usr/bin/env python3
"""Rebuild the tables from result.json. usage: tables.py errors | owner | shared"""

import json
import sys
from pathlib import Path

FACTORS = json.loads(Path(__file__).with_name("result.json").read_text(encoding="utf-8"))["factors"]
ERRORS = {
    "point": "Exact point value at the centroid",
    "owner": "One owner's fitted curl, before sharing",
    "original": "Active shared curl",
    "projected": "Separate screened initialization",
    "shared_taylor": "Shared curl using exact Taylor coefficients",
}
TERMS = {
    "owner": {
        "point_minus_target": "Exact point field minus cell mean",
        "owner_minus_point": "Fitted owner curl minus point field",
        "shared_minus_owner": "Shared curl minus owner curl",
    },
    "shared": {
        "taylor_minus_target": "Exact quadratic Taylor curl minus analytic mean",
        "fit_minus_taylor_intercept": "Replacing Taylor intercept with fitted intercept",
        "fit_minus_taylor_gradient": "Replacing Taylor gradient with fitted gradient",
        "fit_minus_taylor_normal": "Replacing normal curvature",
        "fit_minus_taylor_transverse": "Replacing transverse curvature",
    },
}


def main(table):
    if table == "errors":
        for key, name in ERRORS.items():
            print(f"| {name} | {FACTORS['magnetic_error'][key]:.9f} |")
        return
    terms = FACTORS[f"{table}_path"]["terms"]
    rows = [(name, terms[key]["signed"]) for key, name in TERMS[table].items()]
    for name, value in [*rows, ("Sum", sum(value for _, value in rows))]:
        print(f"| {name} | {value:+.9f} |".replace("| -", "| −"))


if __name__ == "__main__":
    main(sys.argv[1])
