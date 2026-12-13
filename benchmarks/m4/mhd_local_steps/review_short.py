#!/usr/bin/env python3
"""Reduce the independent REANA local/global and restart records."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import tarfile

from cases import short_cases, wave_cases


HERE = Path(__file__).resolve().parent
LIMITS = json.loads((HERE.parents[1] / "m2/c03/freeze_v1.json").read_bytes())["limits"]
STAGE = LIMITS["every_stage"]
GAMMA = 5/3


def f(word):
    return struct.unpack(">d", bytes.fromhex(word.decode()))[0]


def fields(words):
    return tuple(map(f, words))


def magnitude(row):
    return math.hypot(*row)


def initial_state(stream):
    cells = []
    for raw in stream:
        words = raw.split()
        if words[0] == b"MODEL":
            _, _, field_scale, *mean_field = fields(words[1:])
        if words[0] == b"CELL":
            values = fields(words[2:])
            cells.append((values[3], values[4:9], *values[-2:]))
    volume = math.fsum(c[0] for c in cells)
    scales = [math.fsum(c[0]*c[k] for c in cells)/volume for k in (2, 3)]
    scales.append(math.fsum(c[0]*math.sqrt(GAMMA*c[3]/c[2]) for c in cells)/volume)
    totals = [math.fsum(c[1][k] for c in cells) for k in range(5)]
    return (*scales, field_scale), totals, mean_field


def endpoint_fields(rows, scales, mean_field):
    volume = math.fsum(row[0] for row in rows.values())
    mean = [math.fsum(v*b[k] for v, _, _, _, b, _ in rows.values())/volume for k in range(3)]
    divergence = math.sqrt(math.fsum(
        v*((3*v/(4*math.pi))**(1/3)*d/(magnitude(b)+1e-12*scales[3]))**2
        for v, _, _, _, b, d in rows.values())/volume)
    return dict(volume=volume, mean_field=mean,
                normalized_mean_error=None if mean_field is None else math.dist(mean, mean_field)/scales[3],
                dimensionless_divergence_rms=divergence)


def halving_clock(case, events):
    owners = case["n"]**3
    global_ = case["variant"] == "global"
    width = 1/65536 if global_ else 1/(2048 << int(case["variant"]))
    events_per_interval = 1 if global_ else 4
    populations = (owners, 0) if global_ else (owners//2, owners//2)
    expected_events = int(case["end"] / width) * events_per_interval
    off_grid = sum(
        (first, second) != populations or time != i*width/events_per_interval
        or synchronized != int(i % events_per_interval == 0)
        for i, (_, first, second, synchronized, time) in enumerate(events, 1)
    )
    retries = sum(event[0] for event in events)
    return dict(passed=len(events) == expected_events and not off_grid and not retries,
                requested_width=width, expected_events=expected_events,
                observed_events=len(events), off_grid=off_grid, retries=retries)


def summarize(case, archive):
    get = archive.extractfile
    wave = case["program"] == "m2c-alfven"
    local = case["variant"] != "global"
    scales, totals, mean_field = (None, None, None) if wave else initial_state(get("initial.stdout"))
    budget = raw_budget = entropy_budget = projection = mean_error = gcl = observed_mixed = 0.
    rho = pressure = cfl_margin = math.inf
    injection = syncs = riemann = projections = retries = samples = 0
    rows = {}
    histogram = [0]*4
    snapshot = entropy = None
    scientific = hashlib.sha256()
    global_stage = None
    clock_events = []
    for raw in get("evolution.stdout"):
        row = raw.split()
        tag = row[0]
        if tag in (b"SNAPSHOT", b"C03_SNAPSHOT"):
            snapshot = f(row[4])
        elif tag in (b"CELL", b"POLYGON") and snapshot is not None:
            scientific.update(raw)
            if tag == b"CELL":
                volume, mass, mx, my, mz = fields(row[11:16])
                bx, by, bz, density, p = fields(row[21:26])
                rows[row[1]] = (volume, density, p, (mx/mass, my/mass, mz/mass), (bx, by, bz), f(row[-1]))
        elif tag == b"LOCAL_WAVE_SCALES":
            scales = fields(row[1:])
        elif tag == b"WAVE_CLOCK_EVENT":
            clock_events.append((*map(int, row[1:5]), f(row[5])))
        elif tag in (b"LOCAL_EVENT", b"GLOBAL_WAVE_EVENT", b"LOCAL_WAVE_EVENT"):
            if tag == b"LOCAL_EVENT":
                counts = list(map(int, row[5:9]))
                if int(row[4]):
                    syncs += 1
                    histogram = [a + b for a, b in zip(counts, histogram)]
                observed_mixed += int(row[11])
                samples += int(row[12])
                riemann += int(row[13])
                projections += int(row[14])
                retries += int(row[15])
                _, r, p, injection, residual, entropy_residual, *errors = fields(row[17:])
                entropy_budget = max(entropy_budget, abs(entropy_residual))
                raw_budget = max(raw_budget, abs(errors[-1] + injection / conservative_scales[-1]),
                                 *map(abs, errors[:-1]))
            elif tag == b"LOCAL_WAVE_EVENT":
                observed_mixed += int(row[4])
                projections += int(row[5])
                riemann += int(row[6])
                _, r, p, residual, *errors = fields(row[7:])
                syncs += int(row[2] == row[3])
            else:
                _, r, p, residual, *errors = fields(row[2:])
            budget = max(budget, *map(abs, errors))
            rho, pressure, projection = min(rho, r), min(pressure, p), max(projection, residual)
        elif tag == b"LOCAL_MODEL":
            conservative_scales = fields(row[-5:])
        elif tag == b"EVOLUTION":
            conservative_scales = fields(row[-5:])
        elif tag == b"STAGE":
            _, _, dt, limit, residual, geo, _, r, p, *values = fields(row[6:])
            cfl_margin = min(cfl_margin, limit / dt)
            errors = [(current - start) / scale for current, start, scale in
                      zip(values[:5], totals, conservative_scales)]
            raw_budget = max(raw_budget, *map(abs, errors))
            gcl = max(gcl, geo)
            projection = max(projection, residual)
            mean_error = max(mean_error, math.dist(values[5:], mean_field)/scales[3])
            rho, pressure = min(rho, r), min(pressure, p)
            riemann += int(row[5])
            projections += 1
            syncs += int(row[2] == b"corrector")
            global_stage = errors
            if case["fixture"] != "periodic-orszag-tang-v1":
                budget = max(budget, *map(abs, errors))
        elif tag == b"DUAL":
            delta, previous = fields(row[10:12])
            global_stage[4] -= (previous + delta) / conservative_scales[4]
            budget = max(budget, *map(abs, global_stage))
        elif tag == b"DUAL_ENDPOINT":
            injection = f(row[-1])
            entropy = []
        elif tag == b"DUAL_CELL":
            entropy.append(row[-1])
        elif tag == b"LOCAL_ENTROPY":
            injection = f(row[2])
            entropy = row[3:]
    if len(rows) != case["n"]**3 or snapshot != case["end"]:
        raise ValueError(f"{case['name']} has no complete requested endpoint")
    if not local and not wave:
        # The synchronized driver uses two face evaluations per step. Its
        # accepted rate evaluation is represented by the next step's old rate.
        samples = riemann
    end = endpoint_fields(rows, scales, mean_field)
    div_limit = LIMITS["divergence"]["limits"]["periodic-orszag-tang-v1"]
    checks = dict(positive=rho > 0 and pressure > 0,
                  budget=max(budget, entropy_budget) <= STAGE["budget"],
                  projection=projection <= STAGE["projection_residual"],
                  gcl=gcl <= STAGE["gcl"],
                  volume=abs(end["volume"] - 1.) <= STAGE["terminal_unit_volume"],
                  mean=(mean_field is None or max(mean_error, end["normalized_mean_error"])
                        <= STAGE["normalized_mean_field"]),
                  divergence=end["dimensionless_divergence_rms"] <= div_limit)
    if not wave and not local and case["tolerance"] > 0:
        checks["global_half_cfl"] = cfl_margin >= 2.
    clock = halving_clock(case, clock_events) if case.get("halving") else None
    if clock is not None:
        checks["clock"] = clock["passed"]
    return dict(
        passed=all(checks.values()), checks=checks, scales=scales, endpoint=end,
        min_density=rho, min_pressure=pressure, budget=budget, raw_budget=raw_budget,
        entropy_budget=entropy_budget, injection=injection, projection_residual=projection,
        sampled_faces=samples, riemann_solves=riemann, projections=projections,
        synchronized_intervals=syncs, rejected_trials=retries, mixed_faces=int(observed_mixed),
        cell_bins_at_synchronization=histogram, scientific_sha256=scientific.hexdigest(),
        entropy_sha256=None if entropy is None else hashlib.sha256(b" ".join(entropy)).hexdigest(),
        **({"clock": clock} if clock is not None else {}),
    ), rows


def compare(local, reference, scales):
    if local.keys() != reference.keys() or any(local[k][0] != reference[k][0] for k in local):
        raise ValueError("common-chart owner and volume catalogs differ")
    volume = math.fsum(row[0] for row in reference.values())
    norms = (
        lambda a, b: abs(a[1]-b[1]), lambda a, b: abs(a[2]-b[2]),
        lambda a, b: math.dist(a[3], b[3]), lambda a, b: math.dist(a[4], b[4]),
    )
    return {name: math.fsum(reference[k][0]*norm(local[k], reference[k]) for k in reference)/(volume*s)
            for name, norm, s in zip(("density", "pressure", "velocity", "magnetic"), norms, scales)}


def review(directory, halving=False):
    records, science, pairs, missing = {}, {}, {}, []
    for case in wave_cases(halving=True) if halving else short_cases():
        name = case["name"]
        folder = directory / name / "outputs"
        report_path = folder / "case-results.json"
        if not report_path.is_file():
            missing.append(name)
            continue
        record = json.loads(report_path.read_bytes())
        if any(record["case"][key] != value for key, value in case.items()):
            raise ValueError(f"mismatched execution specification for {name}")
        if case["variant"] == "restart" or not record["passed"]:
            records[name] = record
            continue
        try:
            with tarfile.open(folder / "traces.tar.gz") as archive:
                for label, run in record["runs"].items():
                    with archive.extractfile(label + ".stdout") as stream:
                        if hashlib.file_digest(stream, "sha256").hexdigest() != run["stdout"]:
                            raise ValueError(f"unexpected trace contents for {name}/{label}")
                reduced, science[name] = summarize(case, archive)
        except (ValueError, KeyError, OSError) as error:
            records[name] = dict(record, passed=False, reduction_error=str(error))
            continue
        records[name] = dict(record, reduced=reduced, passed=reduced["passed"])
        pairs.setdefault(case["pair"], {})[case["variant"]] = name
    comparisons = {}
    cfl_mixed = False
    for pair, variants in pairs.items():
        if "global" not in variants or len(variants) < 2:
            continue
        base = records[variants["global"]]
        tolerance = base["case"]["tolerance"]
        comparison = {}
        for variant, name in variants.items():
            if variant == "global":
                continue
            local = records[name]["reduced"]
            ref = base["reduced"]
            norms = compare(science[name], science[variants["global"]], ref["scales"])
            checks = dict(fields=max(norms.values()) <= tolerance)
            if halving:
                checks.update(clock=local["clock"]["passed"] and ref["clock"]["passed"],
                              mixed_faces=local["mixed_faces"] > 0)
            if tolerance == 0:
                checks.update(identity=local["scientific_sha256"] == ref["scientific_sha256"]
                              and local["entropy_sha256"] == ref["entropy_sha256"]
                              and local["injection"] == ref["injection"],
                              single_bin=local["mixed_faces"] == 0
                              and local["synchronized_intervals"] == ref["synchronized_intervals"])
            if pair.startswith("mixed-"):
                cfl_mixed |= local["mixed_faces"] > 0
            comparison[variant] = dict(norms=norms, tolerance=tolerance, checks=checks,
                                       passed=all(checks.values()))
        if {"0", "1", "2"} <= comparison.keys():
            coarse, fine = (comparison[k]["norms"]["magnetic"] for k in ("0", "2"))
            comparison["ladder"] = dict(
                coarse=coarse, fine=fine,
                mixed_faces=sum(records[variants[k]]["reduced"]["mixed_faces"] for k in ("0", "1", "2")),
                passed=(fine <= coarse or max(fine, coarse) <= 1e-7)
                and any(records[variants[k]]["reduced"]["mixed_faces"] > 0 for k in ("0", "1", "2")),
            )
        comparisons[pair] = comparison
    return dict(records=records, missing=missing, comparisons=comparisons, cfl_mixed=cfl_mixed,
                passed=not missing and len(comparisons) == (8 if halving else 15)
                and (halving or cfl_mixed)
                and all(r["passed"] for r in records.values())
                and all(r["passed"] for pair in comparisons.values() for r in pair.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--halving", action="store_true")
    args = parser.parse_args()
    verdict = review(args.directory, args.halving)
    args.output.write_text(json.dumps(verdict, indent=2, allow_nan=False) + "\n")
    return 0 if verdict["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
