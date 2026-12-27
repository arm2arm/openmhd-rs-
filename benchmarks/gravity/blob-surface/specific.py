#!/usr/bin/env python3
"""Attribute changes in the signed specific angular momentum of a fixed cube."""
import json
import math
from pathlib import Path


def require(ok, label):
    if not ok:
        raise ValueError(label)


def decompose(core):
    """Terms in j1/j0 - 1. Torques here are time-integrated increments in Lz."""
    start, end = core["initial"], core["final"]
    m0, m1 = start["mass"], end["mass"]
    j0, j1 = start["specific_lz"], end["specific_lz"]
    require(min(m0, m1) > 0 and j0 != 0 and all(map(math.isfinite, (m0, m1, j0, j1))),
            "invalid endpoint")
    for row in (start, end):
        require(row["lz"] == row["angular"][2] and row["mass"] == row["conserved"][0]
                and row["specific_lz"] == row["lz"]/row["mass"], "endpoint normalization")
    require(core["body"][0] == 0., "unsupported mass source")
    increments = {name: core[name + "_torque"][2] for name in ("face", "arm", "body")}
    net = core["surface"][0]
    require(math.isclose(m1-m0, net, abs_tol=1e-12*m1, rel_tol=0.)
            and math.isclose(math.fsum(core["inward"])-math.fsum(core["outward"]), net,
                             abs_tol=1e-12*m1, rel_tol=0.), "mass accounting")
    terms = {name: value/(m1*j0) for name, value in increments.items()}
    terms["mass"] = -net/m1
    actual = j1/j0-1.
    error = abs(math.fsum(terms.values())-actual)
    require(error < 1e-12, "specific angular momentum does not close")
    return dict(terms=terms, measured=actual, residual=error, j0=j0, j1=j1)


def difference(left, right):
    terms = {k: left["terms"][k]-right["terms"][k] for k in left["terms"]}
    change = left["measured"]-right["measured"]
    require(abs(math.fsum(terms.values())-change) < 2e-12, "difference does not close")
    return dict(terms=terms, measured=change)


def review(folder):
    # Reuse the inventory, original-ledger and digest checks of the locked comparison.
    import compare_grid as grid
    manifest = (folder/"provenance.json").read_bytes()
    require(grid.digest(manifest) == "c3ae28e9b985fcffe878f9695ddc29f988a9630bbce21b84bef2ab57e558b2be",
            "different experiment")
    meta = json.loads(manifest)
    prior = grid.review(folder)
    require(prior["passed"] and json.loads(json.dumps(prior)) == json.loads((folder/"summary.json").read_bytes()),
            "prior verdict")
    rows, differences, reflection = {}, {}, {}
    for n, steps in grid.SETTINGS:
        key = f"{n}-{steps}"
        rows[key] = series = {}
        for name in grid.NAMES:
            record = grid.read(folder, meta, name, n, steps)
            series[name] = decompose(record["regions"]["core"])
        for force in ("gravity", "control"):
            delta = difference(series["plus-"+force], series["minus-"+force])
            reflection[key+"-"+force] = max(map(abs, delta["terms"].values()))
    for name in grid.NAMES:
        a, b, c = [rows[f"{n}-{steps}"][name] for n, steps in grid.SETTINGS]
        differences[name] = dict(clock=difference(b, a), grid=difference(c, b))
    return dict(measure="j1/j0 - 1", cases=rows, differences=differences,
                source_sha256=grid.digest(manifest), spin_reflection=reflection,
                largest_closure_error=max(r["residual"] for series in rows.values() for r in series.values()))


if __name__ == "__main__":
    print(json.dumps(review(Path(__file__).resolve().parent / "grid"), sort_keys=True,
                     allow_nan=False, indent=2))
