#!/usr/bin/env python3
"""Replay the 32²–128² cooled sheet at a common step of 1/256."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path

import check as c


HERE = Path(__file__).resolve().parent
SIDES = (32, 64, 128)
LADDER = [(n, "half") for n in SIDES]
SENSITIVITY = [(64, "quarter"), (64, "faint")]
WAVES = LADDER + SENSITIVITY + [(64, "wave")]
REPEATS = c.NULLS + [(32, "half"), (64, "wave")]


def reproduction(original, new):
    """Keep record bytes including line endings. Only build-dependent lines differ."""
    def body(raw):
        lines = raw.splitlines(keepends=True)
        c.require(len(lines) > 2 and lines[0].startswith(b"SHEET_COOLED_V1 ")
                  and lines[-1].startswith(b"COMPLETE "), "invalid repeat envelope")
        return b"".join(lines[1:-1])

    before, after = body(original), body(new)
    return dict(passed=before == after, previous_body_sha256=sha256(before).hexdigest(),
                body_sha256=sha256(after).hexdigest())


def simpson(gamma, rows):
    """Signed change minus integrated continuum RHS along a measured path."""
    count = len(rows)-1
    c.require(count > 0 and count % 2 == 0, "Simpson interval count")
    h = (rows[-1]["t"]-rows[0]["t"])/count
    c.require(h > 0 and all(row["t"] == rows[0]["t"]+i*h for i, row in enumerate(rows)),
              "Simpson sampling times")
    modes = ("dc", "us", "vs", "pc")
    slopes = [c.rhs(row["t"], tuple(row[k] for k in modes), gamma) for row in rows]
    weights = [1] + [4 if i % 2 else 2 for i in range(1, count)] + [1]
    return {key: rows[-1][mode] - rows[0][mode]
            - h/3*math.fsum(w*s[j] for w, s in zip(weights, slopes))
            for j, (key, mode) in enumerate(zip("DUVP", modes))}


def diagnostics(gamma, rows):
    """These signed diagnostics do not contribute to any acceptance decision."""
    reference = c.reference(gamma)
    final = dict(zip(c.MODES, c.vector(rows[-1])))
    signed_error = {k: final[k]-value for k, value in zip(c.MODES, reference[-1])}
    full, decimated = simpson(gamma, rows), simpson(gamma, rows[::2])
    return dict(signed_final=final, signed_final_minus_reference=signed_error,
                simpson_16=full, simpson_8=decimated,
                simpson_cadence_change={k: decimated[k]-full[k] for k in full})


def comparison(gamma, histories):
    # check.convergence names its three positional slots by the earlier grid
    # labels. Keep the decision code intact and report only actual grids below.
    slots = {
        (16, "wave"): histories[32, "half"],     # coarse
        (32, "wave"): histories[64, "half"],     # middle
        (64, "wave"): histories[128, "half"],    # fine
        (32, "half"): histories[64, "quarter"],  # half the middle step
        (32, "weak"): histories[64, "faint"],    # half the middle amplitude
    }
    report = c.convergence(gamma, slots)
    changes = report.pop("differences_32")
    report["differences_64"] = dict(quarter=changes["half"], faint=changes["weak"])
    report["sides"] = list(SIDES)
    report["steps_per_unit"] = 256
    norm = math.sqrt(math.fsum(x*x for row in c.reference(gamma) for x in row))
    report["diagnostic_64_wave_vs_half"] = c.distance(
        list(map(c.vector, histories[64, "wave"])), list(map(c.vector, histories[64, "half"])), norm)
    return report


def review(folder, nulls=False, archive=HERE):
    prior = json.loads((archive/("nulls.json" if nulls else "results.json")).read_bytes())
    old_meta = json.loads((archive/"rows"/"provenance.json").read_bytes())
    old_binary = old_meta["binaries"]["sheet-cooled"]
    c.require(prior["binary"] == old_binary and prior["nulls_only"] is nulls
              and prior["passed"] is nulls, "original verdict or build changed")
    if not nulls:
        c.require(all(prior["comparison"][name]["passed"] is False for name in c.GAMMAS),
                  "original cooled-mode failures missing")
    meta = json.loads((folder/"provenance.json").read_bytes())
    binary = meta["binaries"]["sheet-cooled"]
    reports, ladders = {}, {}
    for name, gamma in c.GAMMAS.items():
        histories = {}
        for n, mode in c.NULLS + ([] if nulls else WAVES):
            key = f"{name}-{n}-{mode}"
            raw = (folder/(key+".txt")).read_bytes()
            c.receipt(raw, meta["runs"][key], binary, name, n, mode)
            rows, error, digest = c.read(raw, name, n, mode, binary)
            result = c.inspect(rows, gamma, mode)
            result.update(endpoint_projection_error=error, checkpoint=digest,
                          sha256=sha256(raw).hexdigest())
            if (n, mode) in REPEATS:
                old = (archive/"rows"/(key+".txt")).read_bytes()
                c.receipt(old, old_meta["runs"][key], old_binary, name, n, mode)
                c.require(prior["cases"][key]["sha256"] == sha256(old).hexdigest()
                          and prior["cases"][key]["passed"], f"{key}: original case changed")
                result["repeat"] = reproduction(old, raw)
                result["passed"] &= result["repeat"]["passed"]
            if (n, mode) in WAVES:
                histories[n, mode] = rows
                result.update(final_D=rows[-1]["dc"], minimum_D_time=min(rows, key=lambda r: r["dc"])["t"],
                              diagnostics=diagnostics(gamma, rows))
            reports[key] = result
        if not nulls:
            ladders[name] = comparison(gamma, histories)
    return dict(passed=all(r["passed"] for r in [*reports.values(), *ladders.values()]),
                binary=binary, nulls_only=nulls, cases=reports, comparison=ladders,
                previous_binary=old_binary, previous_comparison=prior["comparison"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--nulls", action="store_true")
    args = cli.parse_args()
    try:
        result = review(args.folder, args.nulls)
    except (OSError, KeyError, TypeError, ValueError, ArithmeticError) as exc:
        result = dict(passed=False, error=str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(int(not result["passed"]))
