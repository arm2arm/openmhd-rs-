#!/usr/bin/env python3
"""Replay the eight frozen ledgers or check the portable step-by-step entropy bounds."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path

from split import GAMMA, TOL, bound, require, verdict
import streams
import isolated as iso


HERE = Path(__file__).resolve().parent


def interval(actual, gains):
    lower, upper = [actual+gains[k] for k in ("lower", "upper")]
    return dict(lower=lower, upper=upper, verdict=verdict(lower, upper))


def evaluate(before, after, prev, work, faces, grid):
    mean = [(a+b)/2 for a, b in zip(prev.phi, work.phi)]
    signed = {(i, j): flux[0]*(mean[i]-mean[j]) for (i, j), (flux, _, _) in faces.items()}
    closure = math.fsum(signed.values()) + (work.u-prev.u)
    require(abs(closure) < TOL, "face energy and isolated potential change")
    deposits = iso.face_work(faces, prev.phi, work.phi)
    thermal, delta, kick, mass = [], [], [], []
    for i, (start, end) in enumerate(zip(before, after)):
        m, *p, e = end.q
        mass.append(m)
        u = e-math.fsum(v*v for v in p)/(2*m)-grid.volume*math.fsum(v*v for v in end.b)/2
        _, opening = iso.kinetic(start, grid.dt, 1)
        _, closing = iso.kinetic(end, grid.dt, -1)
        require(abs(opening-work.opening[i]) < TOL and abs(deposits[i]-work.face[i]) < TOL
                and abs(deposits[i]-opening-work.closing[i]) < TOL, "archived face work")
        heat = deposits[i]-opening-closing
        require(u > 0 and u-heat > 0, "closing thermal energy")
        thermal.append(u)
        delta.append(heat)
        kick.append(-m*math.log1p(-heat/u)/(GAMMA-1))
    gain = bound(mass, thermal, signed)
    ds = iso.thermal(after, grid.volume)["entropy"] - iso.thermal(before, grid.volume)["entropy"]
    ds_kick = math.fsum(kick)
    return dict(entropy_change=ds, entropy_kick=ds_kick, thermal_kick=math.fsum(delta),
                work_residual=closure, gain=gain, step=interval(ds, gain), kick=interval(ds_kick, gain))


def summarize(case):
    rows = case["steps"]
    require(len(rows) == 32, "step inventory")
    for j, row in enumerate(rows):
        gains = row["gain"]
        sweeps = gains["sweeps"]
        require([r["sweep"] for r in sweeps] == list(range(5)) and sweeps[0]["gain"] == 0.
                and all(abs(r["energy_residual"]) < TOL and r["minimum_energy"] > 0
                        and r["gap"] >= 0 and r["upper"] == r["gain"]+r["gap"] for r in sweeps)
                and all(b["gain"]+TOL >= a["gain"] for a, b in zip(sweeps, sweeps[1:]))
                and gains["lower"] == max(r["gain"] for r in sweeps)
                and gains["upper"] == min(r["upper"] for r in sweeps)
                and gains["lower"] <= gains["upper"]+TOL, "inconsistent sweep bounds")
        require(abs(row["work_residual"]) < TOL
                and row["step"] == interval(row["entropy_change"], gains)
                and row["kick"] == interval(row["entropy_kick"], gains)
                and abs(row["entropy_change"]-case["original"]["step_changes"][j]) < TOL,
                "step binding")
    for name, old in (("thermal_kick", "thermal_kick"), ("entropy_kick", "entropy_kick"),
                      ("entropy_change", "change")):
        require(abs(math.fsum(r[name] for r in rows)-case["original"][old]) < TOL, name)
    return dict(negative_thermal_steps=sum(r["thermal_kick"] < -TOL for r in rows),
                negative_entropy_steps=sum(r["entropy_change"] < -TOL for r in rows),
                step=Counter(r["step"]["verdict"] for r in rows),
                kick=Counter(r["kick"]["verdict"] for r in rows),
                max_gap=max(r["gain"]["upper"]-r["gain"]["lower"] for r in rows),
                max_step_upper=max(r["step"]["upper"] for r in rows),
                min_step_lower=min(r["step"]["lower"] for r in rows),
                max_kick_upper=max(r["kick"]["upper"] for r in rows))


def verify_controls():
    raw = (HERE/"controls/provenance.json").read_bytes()
    jobs = json.loads(raw)["runs"]
    files = {f: sha256((HERE/f).read_bytes()).hexdigest() for f in ("split.py", "test_split.py")}
    require(set(jobs) == {"equal_specific_energy", "capacity", "disconnected", "coupled_faces",
                          "guard", "invalid_inputs"}, "reader controls")
    for key, job in jobs.items():
        data = (HERE/"controls"/(key+".txt")).read_bytes()
        method = "Split.test_"+key
        require(job["inputs"] == files and job["return_code"] == 0
                and job["args"] == ["python3", "-B", "test_split.py", method, "-v"]
                and job["cpu"] == job["threads"] == 1 and job["memory"] == "1Gi"
                and sha256(data).hexdigest() == job["archived_sha256"]
                and sha256(data+b"\n"*job["trailing_lfs_removed"]).hexdigest() == job["output_sha256"]
                and method.encode() in data and data.rstrip().endswith(b"OK"), "control "+key)
    return sha256(raw).hexdigest()


def review(directory):
    controls = verify_controls()
    if directory is None:
        stored = json.loads((HERE/"results.json").read_bytes())
        require(set(stored["cases"]) == set(streams.NAMES), "saved case inventory")
    cases, summaries = {}, {}
    for key in streams.NAMES:
        if directory is None:
            case = stored["cases"][key]
            _, original, job = streams.receipt(key)
            require(all(case[k] == original[k] for k in ("sha256", "work_sha256", "stdout_sha256"))
                    and case["workflow"] == job and case["original"] == original["thermal"], key)
        else:
            case = streams.read(directory, key, evaluate)
        summaries[key] = summarize(case)
        cases[key] = case
    report = dict(cases=cases, summary=summaries, reference=streams.RESULTS,
                  manifest=streams.MANIFEST, controls=controls, tolerance=TOL)
    if directory is None:
        require(stored == report, "changed compact report")
        return summaries
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("native", type=Path, nargs="?", help="raw archive root for full reduction")
    try:
        print(json.dumps(review(cli.parse_args().native), indent=2, allow_nan=False, sort_keys=True))
    except (OSError, KeyError, TypeError, ArithmeticError, IndexError, ValueError) as error:
        cli.exit(2, f"invalid energy evidence: {error}\n")
