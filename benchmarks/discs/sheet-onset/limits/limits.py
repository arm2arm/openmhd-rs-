#!/usr/bin/env python3
"""Identify the first rejected stage in four previously stopped onset trajectories."""
import argparse
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys


ORIGINAL = Path(__file__).resolve().parents[1] / "rows"
# This manifest binds all old compressed and uncompressed hashes and commands.
ORIGINAL_MANIFEST = "6a16e5d261c97ef3927f768563dc8fdf0ee6dd0d7dbe62d0b7b7197b652876d8"
STOPS = {"g2-lead": 1083, "g2-phase": 1082, "g53-lead": 1158, "g53-phase": 1159}
GAMMA = {"g2": 2., "g53": 5/3}
H, DT, CAP = 1/16, 1/256, 0.9
COLUMNS = ("t steps density pressure q reynolds maxwell gravity viscous alpha kinetic magnetic "
           "potential cooled viscous_heat rho_min rho_max p_min p_max budget net_gravity "
           "gravity_balance mean_b centred face variance variance_y").split()
OLD_COLUMNS = COLUMNS + ["blend_work", "blend_peak"]


def require(ok, label):
    if not ok:
        raise ValueError(label)


def numbers(parts):
    values = list(map(float, parts))
    require(all(map(math.isfinite, values)), "nonfinite value")
    return values


def compare(actual, expected, label):
    error = abs(actual - expected)
    scaled = error / max(1., abs(expected))
    require(math.isfinite(scaled) and scaled <= 1e-11, f"{label}: {actual} vs {expected}")
    return scaled


def packet(directory, key, job, binary, args, old=False):
    packed = (directory / (key + (".txt.gz" if old else ".txt"))).read_bytes()
    lfs = job["trailing_lfs_removed"]
    require(job["args"] == ["timeout", "1800", "./solver", *args]
            and job["inputs"] == {"solver": binary} and job["return_code"] == int(old)
            and job["cpu"] == job["threads"] == 1 and job["memory"] == "2Gi"
            and (job.get("compression") == "gzip" if old else not job.get("compression"))
            and lfs in (0, 1) and sha256(packed).hexdigest() == job["archived_sha256"],
            key + " receipt")
    raw = gzip.decompress(packed) if old else packed
    require(sha256(raw + b"\n" * lfs).hexdigest() == job["output_sha256"], key + " stdout")
    return raw


def state(parts, step, columns):
    require(len(parts) == len(columns)+1 and parts[0] == "ROW", f"missing ROW at {step}")
    r = dict(zip(columns, numbers(parts[1:])))
    require(r["steps"] == step and r["t"] == step*DT, "sample clock")
    return r


def reference(meta, key):
    name, mode = key.split("-")
    old_key = key + "-6"
    binary = meta["binaries"]["sheet-onset"]
    raw = packet(ORIGINAL, old_key, meta["runs"][old_key], binary, [name, mode, "6"], old=True)
    lines = raw.decode("ascii").splitlines()
    stop = STOPS[key]
    require(len(lines) == 4+(stop-1)//16
            and lines[0] == f"SHEET_ONSET_V1 {name} {mode} 6 {binary}"
            and lines[1].split() == ["COLUMNS", *OLD_COLUMNS]
            and lines[-1] == f'Error: "step {stop}: step exceeds shearing face CFL bound"',
            key + " original trajectory")
    return [state(line.split(), i*16, OLD_COLUMNS) for i, line in enumerate(lines[2:-1])]


def stage(parts, step, j, gamma):
    require(len(parts) == 10 and parts[:3] == ["LIMIT", str(step), str(j)], "stage sequence")
    cell = int(parts[4])
    t, signal, transport, low, high, conductance = numbers([parts[3], *parts[5:]])
    require(t == (step-1+(0., 1., 0.5)[j-1])*DT and 0 <= cell < 128**2, "stage epoch or cell")
    require(0 < low <= 1 <= high and min(signal, transport, conductance) > 0, "stage bounds")

    r = (1.5*t) % 1
    expected = 2*0.06*(2-r*(1-r))
    viscous = 4*0.001*high/(low*H**2)
    thermal = (gamma-1)*expected/(low*H**2)
    errors = dict(conductance=compare(conductance, expected, "conductance"),
                  transport=compare(transport, viscous+thermal, "transport rate"))
    total = DT*(signal+transport)
    independent = DT*(signal+viscous+thermal)
    require(math.isfinite(total) and math.isfinite(independent)
            and abs(total-CAP) > 1e-13 and abs(independent-CAP) > 1e-13
            and (total > CAP) == (independent > CAP), "ambiguous threshold")
    # The earlier runs stopped at the face check, after passing the transport check.
    require(DT*transport <= CAP and DT*(viscous+thermal) <= CAP, "transport-only rejection")
    return dict(step=step, stage=j, time=t, cell=cell, signal=signal, transport=transport,
                low=low, high=high, conductance=conductance, viscous=viscous, thermal=thermal,
                signal_cost=DT*signal, transport_cost=DT*transport, viscous_cost=DT*viscous,
                thermal_cost=DT*thermal, total=total, reconstructed_total=independent,
                signal_over_cap=DT*signal/CAP, transport_over_cap=DT*transport/CAP,
                total_over_cap=total/CAP, margin=CAP-total,
                signal_alone_exceeds=DT*signal > CAP, transport_alone_exceeds=DT*transport > CAP), errors


def windows(samples, gamma):
    """Report only complete unit intervals of the prior energy account."""
    def energy(r):
        return r["pressure"]/(gamma-1) + r["kinetic"] + r["potential"] + r["magnetic"]

    out = []
    for i in range(0, len(samples)-16, 16):
        rows = samples[i:i+17]
        first, last = rows[0], rows[-1]

        def mean(k):
            return math.fsum((a[k]+b[k])/32 for a, b in zip(rows, rows[1:]))

        cooling = last["cooled"] - first["cooled"]
        require(cooling > 0, "unit-window cooling")
        work = 1.5*math.fsum(mean(k) for k in ("reynolds", "maxwell", "gravity", "viscous"))
        law = mean("pressure")/((gamma-1)*20*cooling)-1
        residual = (energy(last)-energy(first)+cooling-work)/cooling
        out.append(dict(start=first["t"], end=last["t"], cooling_error=law,
                        residual_over_cooling=residual, passed=abs(law) < .001 and abs(residual) < .1))
    return out


def read(raw, name, mode, binary, stop, original):
    stream = iter(raw.decode("ascii").splitlines())
    require(next(stream, "") == f"SHEET_LIMITS_V1 {name} {mode} {binary}"
            and len(original) == 1+(stop-1)//16, "case or reference length")
    errors = dict(trajectory=0., extrema=0., transport=0., conductance=0.)
    samples = []

    def sample(step):
        r = state(next(stream, "").split(), step, COLUMNS)
        source = original[len(samples)]
        for k in COLUMNS:
            diff = compare(r[k], source[k], f"ROW {step} {k}")
            errors["trajectory"] = max(errors["trajectory"], diff)
        samples.append(r)

    sample(0)
    accepted, attempted = [], []
    rejected = None
    for step in range(1, stop+1):
        for j in (1, 2, 3):
            row, mismatch = stage(next(stream, "").split(), step, j, GAMMA[name])
            for k, err in mismatch.items():
                errors[k] = max(errors[k], err)
            # The opening cooling half-step preserves the sampled densities.
            if j == 1 and (step-1) % 16 == 0:
                for k, column in (("low", "rho_min"), ("high", "rho_max")):
                    diff = compare(row[k], samples[-1][column], "opening density")
                    errors["extrema"] = max(errors["extrema"], diff)
            if row["total"] > CAP:
                require(step == stop, "early rejection")
                rejected = row
                break
            if step == stop:
                attempted.append(row)
            else:
                accepted.append(row)
        if step % 16 == 0 and step < stop:
            sample(step)
    require(rejected is not None, "missing expected rejection")
    trailer = next(stream, "").split()
    require(len(trailer) == 6 and trailer[:3] == ["REJECT", str(stop), str(rejected["stage"])]
            and float(trailer[3]) == (stop-1)*DT and re.fullmatch("[0-9a-f]{64}", trailer[4])
            and trailer[4] == trailer[5] and next(stream, None) is None, "rollback or trailer")
    complete = windows(samples, GAMMA[name])
    require(all(w["passed"] for w in complete), "completed window no longer reproduced")
    def peak(rows):
        return max(rows, key=lambda x: x["total"])

    return dict(passed=True, first_rejected_step=stop, last_accepted_time=(stop-1)*DT,
                accepted_steps=stop-1, accepted_stages=len(accepted),
                evaluated_stages=len(accepted)+len(attempted)+1, samples=len(samples),
                compared_values=len(samples)*len(COLUMNS), first_sample=samples[0], last_sample=samples[-1],
                first_accepted=accepted[0], last_accepted=accepted[-1], peak_accepted=peak(accepted),
                passed_trial_stages=attempted, peak_before_rejection=peak(accepted+attempted),
                rejected=rejected, rollback=dict(before=trailer[4], after=trailer[5], identical=True),
                max_scaled_errors=errors, complete_windows=len(complete), windows=complete)


def review(directory):
    source = (ORIGINAL / "provenance.json").read_bytes()
    require(sha256(source).hexdigest() == ORIGINAL_MANIFEST, "changed original manifest")
    previous = json.loads(source)
    meta = json.loads((directory / "provenance.json").read_bytes())
    binary = meta["binaries"]["sheet-onset"]
    require(re.fullmatch("[0-9a-f]{64}", binary) and re.fullmatch("[0-9a-f]{40}", meta["revision"]),
            "binary or source identity")
    results = {}
    for key, stop in STOPS.items():
        name, mode = key.split("-")
        raw = packet(directory, key, meta["runs"][key], binary, ["limits", name, mode])
        results[key] = read(raw, name, mode, binary, stop, reference(previous, key))
    return dict(passed=True, revision=meta["revision"], binary=binary,
                original_manifest=ORIGINAL_MANIFEST, original_binary=previous["binaries"]["sheet-onset"],
                cases=results, samples=sum(r["samples"] for r in results.values()),
                evaluated_stages=sum(r["evaluated_stages"] for r in results.values()),
                compared_values=sum(r["compared_values"] for r in results.values()),
                complete_windows=sum(r["complete_windows"] for r in results.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    try:
        report = review(parser.parse_args().rows)
    except (ValueError, KeyError, TypeError, OSError, ArithmeticError, EOFError) as error:
        print(json.dumps(dict(passed=False, error=str(error))))
        sys.exit(1)
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
