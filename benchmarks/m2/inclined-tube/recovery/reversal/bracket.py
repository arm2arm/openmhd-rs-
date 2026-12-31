"""Combine the two fine responses over the same time as one coarse interval."""
import json
import math
from pathlib import Path

from records import (BANDS, FULL, METRICS, RULES, TERMS, TOL, WINDOWS, effects,
                     mesh, require, windows)


def close(start, end, changes):
    require(abs(sum(changes[k] for k in ("face", "projection", "screen"))-changes["net"]) <= TOL
            and abs(changes["net"]+changes["native_minus_common"]-changes["native_net"]) <= TOL
            and abs(changes["native_net"]-end+start) <= TOL, "native window closure")


def band(v):
    start, target, projected, final, native = v
    return dict(face=target-start, projection=projected-target, screen=final-projected,
                net=final-start, native_net=native-start, native_minus_common=native-final)


def contrast(coarse, fine, j, pair, name):
    pieces = [(sign, trials[pair][k]) for sign, n, trials in ((-1, 16, coarse), (1, 32, fine))
              for k in windows(n, j)]

    def combine(values):
        return {key: math.fsum(s*row[key] for s, row in values) for key in values[0][1]}

    result = {}
    for key in METRICS:
        values = []
        for sign, item in pieces:
            rule = item["rules"][name]
            rates = dict(rule["rates"][key], **rule["emf"]["rates"][key])
            values.append((sign*item["dt"], rates))
        result[key] = combine(values)
    result["regions"] = {
        label: combine([(s, band(item["rules"][name]["groups"][label])) for s, item in pieces])
        for label in BANDS}
    for key in (*TERMS, "native_net", "native_minus_common"):
        require(abs(sum(r[key] for r in result["regions"].values())-result["axial"][key]) <= TOL,
                "summed regional response")
    return result


def native_window(saved, changes, j, name):
    def diff(t, key):
        a, b = [m["frames"][1+(t-10)*(m["n"]//16)]["fields"][name] for m in saved]
        if key in BANDS:
            idx = BANDS.index(key)
            return b["groups"][str(j)][idx]-a["groups"][str(j)][idx]
        return b[key]-a[key]

    result = {}
    for key in ("energy", "axial", *BANDS):
        start, end = diff(j, key), diff(j+1, key)
        change = changes["regions"][key] if key in BANDS else changes[key]
        close(start, end, change)
        result[key] = dict(start=start, after_face=start+change["face"],
                           after_projection=start+change["face"]+change["projection"],
                           end=end, **change)
    return result


def comparison(jobs):
    require(len(jobs) == 8 and len({j["name"] for j in jobs.values()}) == 8
            and len({j["inputs"]["solver"] for j in jobs.values()}) == 1
            and len({j["inputs"]["frames.py"] for j in jobs.values()}) == 1, "histories")
    (lo, coarse), (hi, fine) = [mesh(n, jobs) for n in (16, 32)]
    responses = []
    for j in WINDOWS:
        pairs = {p: {r: contrast(coarse, fine, j, p, r) for r in RULES} for p in FULL}
        native = {rule: native_window((lo, hi), pairs[p][rule], j, rule)
                  for p, rule in (("dd", "drift"), ("ll", "local"))}
        by_rule = {r: {term: effects(*(pairs[p][r]["axial"][term] for p in FULL))
                       for term in TERMS} for r in RULES}
        switch = {p: {term: pairs[p]["drift"]["axial"][term]-pairs[p]["local"]["axial"][term]
                      for term in TERMS} for p in FULL}
        responses.append(dict(start_tick=j, pairs=pairs, native=native, effects=by_rule,
                              drift_minus_local_faces=switch))
    samples = [v for mesh_data in (coarse, fine) for history in mesh_data.values()
               for v in history.values()]
    rules = [result for v in samples for result in v["rules"].values()]
    checks = {k: max(r["checks"][k] for r in rules) for k in rules[0]["checks"]}
    checks["archive"] = max(v["archive_error"] for v in samples)
    checks["native_fourier"] = max(r["native"]["prediction_error"] for r in rules)
    checks["divergence_rms"] = [max(r["divergence_rms"][i] for r in rules) for i in range(3)]
    checks["native_minus_common_axial"] = max(
        abs(r["emf"]["rates"]["axial"]["native_minus_common"]) for r in rules)
    return dict(grids=[lo, hi], maxima=checks, windows=responses)


if __name__ == "__main__":
    print(json.dumps(comparison(json.loads(Path("measurements.json").read_bytes())),
                     indent=2, sort_keys=True, allow_nan=False))
