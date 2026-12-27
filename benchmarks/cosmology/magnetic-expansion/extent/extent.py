#!/usr/bin/env python3
"""Compare volume and longest-side screening on identical expanding wave strips."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
if not (HERE / "check.py").is_file():  # flat test packet or repository checkout
    sys.path.insert(0, str(HERE.parent))
import check
from check import require
import time_split
import width


FOLLOWUP = "0401782b7699897f6fcc6216e3c84e44b0e09f3d399dfedee4635cf702d4a37e"
HOMOGENEOUS = "homogeneous_expansion"
GRIDS = ("alfven_8", "alfven_16", "alfven_32", "alfven_32_wide")
METHODS = ("volume", "extent")
CLOCKS = {"nominal": "", "half": "_half_step"}
SPECS = {HOMOGENEOUS: (8, 4, 16, 0.)}
for grid in GRIDS:
    n, steps, limit = check.CASES[grid.removesuffix("_wide")]
    for factor, suffix in enumerate(CLOCKS.values(), 1):
        SPECS[grid + suffix] = (n, 8 if "wide" in grid else 4, factor * steps, limit)
HISTORICAL = set(SPECS) - {"alfven_8_half_step", "alfven_32_half_step"}
PHYSICAL = ("EXPAND ", "MODE ", "TRANSVERSE ")


def unique(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result), "duplicate receipt key")
    return result


def receipt(job, binary, name, raw):
    removed = job["trailing_lfs_removed"]
    require(job["args"] == ["./solver", name, "--exact", "--nocapture"]
            and job["inputs"] == {"solver": binary} and job["return_code"] == 0
            and job["cpu"] == job["threads"] == 1 and job["memory"] == "2Gi"
            and not job.get("compression") and type(removed) is int and removed in (0, 1),
            f"{name}: invocation")
    arch, cores, _, memory = job["resources"]
    require((arch, cores, memory) == ("x86_64", "1", "2147483648"),
            f"{name}: observed resources")
    require(sha256(raw).hexdigest() == job["archived_sha256"]
            and sha256(raw + b"\n" * removed).hexdigest() == job["output_sha256"],
            f"{name}: archived or native output hash")


def inventory(meta):
    binary = meta["binaries"]["magnetic_expansion"]
    require(re.fullmatch("[a-f0-9]{64}", binary) and re.fullmatch("[a-f0-9]{40}", meta["revision"])
            and meta["profile"] == "release" and meta["lto"] == "off"
            and meta["codegen_units"] == 16, "build identity")
    expected = {method + "_" + case for method in METHODS for case in SPECS}
    # The receipt also contains separate unit and rate probes. Check names
    # and invocations so an extra copy under an unrelated key cannot hide.
    prefix = re.compile(r"(volume|extent)_(alfven_[0-9]|homogeneous_expansion)")
    jobs = {k for k, job in meta["runs"].items() if prefix.match(k)
            or (len(job["args"]) >= 2 and job["args"][0] == "./solver"
                and prefix.match(job["args"][1]))}
    require(jobs == expected and len({meta["runs"][k]["name"] for k in jobs}) == len(jobs),
            "missing, unexpected or duplicated wave workflow")
    return binary


def scale(method, n, side):
    require(method in METHODS, "unknown screen normalization")
    return 1 / n**2 if method == "extent" else (n * side**2)**(-2/3)


def diagnostics(method, case, rows):
    """Check synchronization with the physical records, including the final plane."""
    n, side, steps, limit = SPECS[case]
    sequence = ["SOLVE", "EXPAND"] if limit else ["TRANSVERSE", "SOLVE", "EXPAND"]
    count = n * side**2 if limit else 0
    require([tag for tag, _ in rows] == sequence * steps + ["MODE"] * count,
            f"{case}: row order or inventory")
    expected = scale(method, n, side)
    maxima = [0.] * 5
    leak = 0.
    for j in range(1, steps + 1):
        end = j * len(sequence)
        if not limit:
            step, field = rows[end - 3][1]
            require(step == j and 0 <= field < 1e-10, f"{case}: homogeneous Bc at {j}")
            leak = max(leak, field)
        step, s, predictor, corrector, ac, phic = rows[end - 2][1]
        discrepancy = abs(s - expected)
        require(step == j and rows[end - 1][1][:2] == [n, j] and discrepancy <= 1e-14
                and all(math.isfinite(x) and x >= 0 for x in (predictor, corrector, ac, phic)),
                f"{case}: solve record {j}")
        maxima = list(map(max, maxima, (discrepancy, predictor, corrector, ac, phic)))
    result = dict(zip(("scale_error", "predictor_residual", "corrector_residual",
                       "max_abs_ac", "max_abs_phic"), maxima))
    result.update(scale=expected, residual_pass=max(maxima[1:3]) <= 1e-9)
    if not limit:
        result["homogeneous_peak"] = leak
    return result


def echo(case, rows, historical):
    physical = [(tag, values) for tag, values in rows if tag != "SOLVE"]
    require(physical == historical, f"{case}: changed historical physical records")
    return len(physical)


def history():
    directory = HERE.parent / "followup"
    raw = (directory / "provenance.json").read_bytes()
    require(sha256(raw).hexdigest() == FOLLOWUP, "changed followup manifest")
    meta = json.loads(raw, object_pairs_hook=unique)
    require(meta["revision"] == time_split.REVISION and meta["runs"].keys() == HISTORICAL,
            "wrong followup revision or inventory")
    frames = {}
    for case, job in meta["runs"].items():
        path = directory / (case + ".txt")
        receipt(job, meta["binaries"]["magnetic_expansion"], case, path.read_bytes())
        frames[case] = list(check.records(path, case, PHYSICAL))
    old = width.review(directory)
    require(old["individual_pass"] and old["clocks_pass"]
            and old["original_ladder"] == [True, False]
            and old["fixed_width_pairs"] == [False, True], "historical decisions changed")
    return frames, dict(revision=meta["revision"], manifest=FOLLOWUP,
                        original_ladder=old["original_ladder"],
                        fixed_width_pairs=old["fixed_width_pairs"])


def ladder(cases, suffix):
    errors = [cases[grid + suffix]["joint"] for grid in GRIDS]
    varying = [errors[0] >= 2 * errors[1], errors[1] >= 2 * errors[2]]
    # Only the last two resolutions have a pair at transverse width 1/4.
    fixed = errors[1] >= 2 * errors[3]
    return dict(varying=varying, fixed=fixed, joint=dict(zip(GRIDS, errors)),
                passed=all(varying) and fixed)


def clock_change(coarse, fine):
    nominal, exact = coarse
    half, other = fine
    require(exact == other and len(nominal) == len(half) == len(exact) == 2,
            "incompatible paired wave references")
    q, b = map(check.relative_difference, nominal, half, exact)
    return dict(q=q, field=b, passed=max(q, b) < 1e-3)


def method_report(directory, meta, binary, method, historical):
    cases, samples, waves = {}, {}, {}
    for case, (n, side, steps, limit) in SPECS.items():
        name = method + "_" + case
        job = meta["runs"][name]
        path = directory / (name + ".txt")
        raw = path.read_bytes()
        receipt(job, binary, name, raw)
        rows = list(check.records(path, name, PHYSICAL + ("SOLVE ",)))
        # check.records deliberately selects named tags. Reject stray body lines too.
        body = raw.decode("ascii").splitlines()
        start = body.index("running 1 test") + 1
        finish = next(i for i, line in enumerate(body) if line.startswith("test result:"))
        lines = [line.removeprefix(f"test {name} ... ") for line in body[start:finish] if line]
        require(len(lines) == len(rows) + 1 and lines[-1] == "ok", f"{name}: unexpected stdout")
        solve = diagnostics(method, case, rows)
        report, sample = check.check(directory, name, spec=(n, steps, limit), side=side)
        if method == "volume" and case in historical:
            report["historical_rows_exact"] = echo(case, rows, historical[case])
        report.update(n=n, side=side, intervals=steps, solve=solve,
                      archived_sha256=job["archived_sha256"], output_sha256=job["output_sha256"])
        if limit:
            samples[case] = sample
            waves[case] = time_split.wave(path, name, report)
        cases[case] = report
    ladders = {clock: ladder(cases, suffix) for clock, suffix in CLOCKS.items()}
    changes = {grid: clock_change(samples[grid], samples[grid + "_half_step"]) for grid in GRIDS}
    widths = {}
    for clock, suffix in CLOCKS.items():
        # Positive differences denote an increase on widening, as in screen/RESULTS.md.
        diff = time_split.contrast(waves["alfven_32_wide" + suffix], waves["alfven_32" + suffix])
        require(all(abs(row["time"]) < 1e-13 for row in diff.values()), "time map depends on width")
        widths[clock] = diff
    individual = all(r.get("wave_pass", True) and r["solve"]["residual_pass"] for r in cases.values())
    clocks = all(c["passed"] for c in changes.values())
    return dict(cases=cases, ladders=ladders, clock_changes=changes, waves=waves,
                width_contrasts=widths, individual_pass=individual, clocks_pass=clocks,
                passed=individual and clocks and all(row["passed"] for row in ladders.values()))


def review(directory):
    raw = (directory / "provenance.json").read_bytes()
    meta = json.loads(raw, object_pairs_hook=unique)
    binary = inventory(meta)
    historical, previous = history()
    results = {m: method_report(directory, meta, binary, m, historical) for m in METHODS}
    volume, extent = results["volume"], results["extent"]
    require(volume["ladders"]["nominal"]["varying"] == previous["original_ladder"]
            and [volume["ladders"][c]["fixed"] for c in CLOCKS] == previous["fixed_width_pairs"],
            "volume ladder differs from the original decisions")
    paired = {case: time_split.contrast(extent["waves"][case], base)
              for case, base in volume["waves"].items()}
    require(all(abs(row["time"]) < 1e-13 for diff in paired.values() for row in diff.values()),
            "time map depends on screen")
    return dict(revision=meta["revision"], binary=binary, manifest=sha256(raw).hexdigest(),
                historical=previous, extent_minus_volume=paired, **results,
                passed=extent["passed"] and volume["individual_pass"] and volume["clocks_pass"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    try:
        report = review(parser.parse_args().rows)
        print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    except (OSError, KeyError, TypeError, IndexError, AttributeError, ArithmeticError,
            ValueError, StopIteration) as error:
        parser.exit(2, f"invalid wave archive: {error}\n")
    return int(not report["passed"])


if __name__ == "__main__":
    sys.exit(main())
