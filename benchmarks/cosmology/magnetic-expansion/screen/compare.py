#!/usr/bin/env python3
"""Replay the static strip probe and separate geometry from screen scale."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys


CASES = {"strip_16": (16, 4), "strip_32": (32, 4), "strip_32_wide": (32, 8)}
PREFIX = "moving3::projection::strips::"
RATE_MANIFEST = "3260e9daa6f409d048d8fcb67cd6e23217310097d6428dfcd9e10d45fba205f2"
WIDTH_MANIFEST = "0401782b7699897f6fcc6216e3c84e44b0e09f3d399dfedee4635cf702d4a37e"
TOL = 1e-9
NATIVE_TOL = 1e-11


def require(ok, label):
    if not ok:
        raise ValueError(label)


def receipt(job, solver, name, body):
    """Check both the saved bytes and the original workflow stdout."""
    trim = job["trailing_lfs_removed"]
    require(re.fullmatch("[0-9a-f]{64}", solver)
            and job["args"] == ["./solver", name, "--exact", "--nocapture"]
            and job["inputs"] == {"solver": solver} and job["return_code"] == 0
            and job["threads"] == job["cpu"] == 1 and job["memory"] == "2Gi"
            and trim in (0, 1)
            and sha256(body).hexdigest() == job["archived_sha256"]
            and sha256(body + b"\n"*trim).hexdigest() == job["output_sha256"],
            f"{name} invocation or stdout")


def records(body, name):
    lines = [line for line in body.decode("ascii").splitlines() if line]
    prefix = f"test {name} ... "
    require(len(lines) >= 5 and lines[0] == "running 1 test"
            and lines[-1].startswith("test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured;")
            and sum(line.startswith(prefix) for line in lines) == 1, f"{name} harness")
    # libtest may print its prefix before the first measurement or before 'ok'.
    require(lines[1].startswith(prefix) or lines[-2] == prefix+"ok", f"{name} test identity")
    rows = [line.removeprefix(prefix) for line in lines[1:-1]]
    require(rows[-1] == "ok", f"{name} missing completion")
    return [line.split() for line in rows[:-1]]


def values(row, tag, count):
    require(len(row) == count+1 and row[0] == tag, f"invalid {tag} row")
    numbers = list(map(float, row[1:]))
    require(all(map(math.isfinite, numbers)), f"nonfinite {tag} row")
    return numbers


def strip(key, body, original):
    n, side = CASES[key]
    source_sides = [side] if n == 16 else [side, 12-side]
    rows = records(body, PREFIX+key)
    require(len(rows) == 1+len(source_sides), f"{key} screen inventory")
    nx, ny, eigenvalue, diag, eigen_residual, spread, raw, target = values(rows[0], "STRIP", 8)
    require((nx, ny) == (n, side) and eigenvalue > 0 and diag > 0
            and 0 <= eigen_residual <= TOL and 0 <= spread <= TOL
            and abs(raw-target) > 1e-6, f"{key} eigenpair, grid or initial defect")
    differences = dict(raw=raw-original["raw"], target=target-original["target"])
    screens = {}
    for fields, source in zip(rows[1:], source_sides):
        nx, ny, width, scale, predicted, observed, bias, residual = values(fields, "SCREEN", 8)
        require((nx, ny, width) == (n, side, source) and 0 <= residual <= TOL,
                f"{key} screen source or true residual")
        expected = (n*source**2)**(-2/3)
        shift = expected*diag
        theory = (shift/(eigenvalue+shift))**2
        measured = (bias-target)/(raw-target)
        require(abs(scale-expected) <= TOL and abs(predicted-theory) <= TOL
                and abs(observed-measured) <= TOL and abs(measured-theory) <= TOL
                and abs(observed-predicted) <= TOL, f"{key} scale or screened response")
        if source == side:
            differences["corrected"] = bias-original["corrected"]
        screens[str(source)] = dict(scale=scale, predicted=predicted, observed=observed,
                                    bias=bias, residual=residual, expected_scale=expected,
                                    theory=theory, measured=measured, difference=measured-theory)
    require(all(abs(v) <= NATIVE_TOL for v in differences.values()), f"{key} native rate mismatch")
    return dict(n=n, side=side, eigenvalue=eigenvalue, diagonal=diag,
                eigen_residual=eigen_residual, relative_diagonal_spread=spread,
                raw=raw, target=target, native_minus_archive=differences, by_source_side=screens)


def decompose(nn, nw, wn, ww):
    """First index is geometry, second is screen source, ordered narrow then wide."""
    require(all(map(math.isfinite, (nn, nw, wn, ww))), "nonfinite bias")
    total = ww-nn
    scale_first = dict(scale=nw-nn, geometry=ww-nw)
    geometry_first = dict(geometry=wn-nn, scale=ww-wn)
    average = {k: (scale_first[k]+geometry_first[k])/2 for k in ("scale", "geometry")}
    return dict(narrow_native=nn, narrow_with_wide_scale=nw, wide_with_narrow_scale=wn,
                wide_native=ww, wide_minus_narrow=total, scale_first=scale_first,
                geometry_first=geometry_first, symmetric=average,
                interaction=math.fsum([ww, -wn, -nw, nn]),
                signed_share={k: v/total if total else None for k, v in average.items()},
                closure=math.fsum([*average.values(), -total]))


def prerequisites():
    # Keep the synthetic controls independent of the historical files.
    parent = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(parent))
    import rates
    import width
    for folder, expected in ((parent/"rates", RATE_MANIFEST), (parent/"followup", WIDTH_MANIFEST)):
        manifest = (folder/"provenance.json").read_bytes()
        require(sha256(manifest).hexdigest() == expected, f"changed {folder.name} receipts")
        meta = json.loads(manifest)
        for name, run in meta["runs"].items():
            receipt(run, meta["binaries"]["magnetic_expansion"], name, (folder/f"{name}.txt").read_bytes())
    old = width.review(parent/"followup")
    require(old["individual_pass"] and old["clocks_pass"]
            and old["original_ladder"] == [True, False]
            and old["fixed_width_pairs"] == [False, True], "changed historical width decisions")
    return rates.review(parent/"rates")["cases"], {k: old[k] for k in (
        "individual_pass", "clocks_pass", "original_ladder", "fixed_width_pairs")}


def review(directory):
    manifest = (directory/"provenance.json").read_bytes()
    meta = json.loads(manifest)
    solver = meta["binaries"]["mhd_vector_pot"]
    require(re.fullmatch("[0-9a-f]{40}", meta["revision"]) and meta["profile"] == "release"
            and meta["lto"] == "off" and meta["codegen_units"] == 16
            and set(meta["runs"]) == set(CASES), "strip build or run inventory")
    rates, legacy = prerequisites()
    cases = {}
    for key in CASES:
        body = (directory/f"{key}.txt").read_bytes()
        receipt(meta["runs"][key], solver, PREFIX+key, body)
        name = "alfven_initial_rate_" + key.removeprefix("strip_")
        cases[key] = strip(key, body, rates[name])
    narrow = cases["strip_32"]["by_source_side"]
    wide = cases["strip_32_wide"]["by_source_side"]
    contrast = decompose(narrow["4"]["bias"], narrow["8"]["bias"],
                         wide["4"]["bias"], wide["8"]["bias"])
    return dict(revision=meta["revision"], solver=solver, manifest=sha256(manifest).hexdigest(),
                rate_manifest=RATE_MANIFEST, width_manifest=WIDTH_MANIFEST, legacy=legacy,
                cases=cases, corrected_bias_32=contrast)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    print(json.dumps(review(parser.parse_args().rows), indent=2, allow_nan=False, sort_keys=True))
