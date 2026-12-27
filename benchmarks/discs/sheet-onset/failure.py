#!/usr/bin/env python3
"""Replay the two complete controls and four CFL stops without extrapolating a missing sample."""
import gzip
from hashlib import sha256
import json
import re

import onset as o
from onset import require

STOPS = {"g2-lead-6": 1083, "g2-phase-6": 1082, "g53-lead-6": 1158, "g53-phase-6": 1159}
SOLVER = "1844969bda972ad66ed5983e9082060fd2fd26dcb838a838704e45115f558ecd"
SOURCE = "24fceeb4aaad4bb580cd97ac14ce4ce7a3bc9db4"


def partial(key, job, directory):
    name, mode, end = key.split("-")
    packed = (directory/(key+".txt.gz")).read_bytes()
    raw = gzip.decompress(packed)
    require(job["name"] == "om26-nsw24fc6-"+key+".1" and job["inputs"] == {"solver": SOLVER}
            and job["return_code"] == 1 and job["args"] == ["timeout", "1800", "./solver", name, mode, end]
            and job["cpu"] == job["threads"] == 1 and job["memory"] == "2Gi"
            and job["compression"] == "gzip" and job["trailing_lfs_removed"] == 0
            and sha256(packed).hexdigest() == job["archived_sha256"]
            and sha256(raw).hexdigest() == job["output_sha256"], key+" receipt")
    lines = raw.decode("ascii").splitlines()
    require(lines[0] == f"SHEET_ONSET_V1 {name} {mode} 6 {SOLVER}"
            and lines[1].split() == ["COLUMNS", *o.COLUMNS], key+" header")
    error = re.fullmatch(r'Error: "step ([0-9]+): step exceeds shearing face CFL bound"', lines[-1])
    require(error and int(error[1]) == STOPS[key] and len(lines) == 4+(STOPS[key]-1)//16, key+" stop")
    gamma = o.cooled.GAMMAS[name]
    rows = []
    for i, line in enumerate(lines[2:-1]):
        rows.append(o.record(line, i, gamma, rows[-1] if rows else None))
    check = o.compare(o.reconstruct(o.seed(o.N, gamma, mode), gamma, 0), rows[0])
    windows = [o.window(rows[j:j+17], gamma) for j in range(0, len(rows)-16, 16)]
    crossing = {k: next((r["t"] for r in rows if r[k+"_max"] >= 1.25*r[k+"_min"]), None)
                for k in ("rho", "p")}
    return dict(passed=False, stop=STOPS[key], accepted_time=(STOPS[key]-1)/256,
                samples=len(rows), initial_error=check, last=rows[-1], first_contrast=crossing,
                max_budget=max(r["budget"] for r in rows),
                max_gravity_error=max(abs(r["gravity_balance"]) for r in rows),
                windows=windows, passed_completed_windows=all(w["passed"] for w in windows))


def review(directory):
    meta = json.loads((directory/"provenance.json").read_bytes())
    require(meta["revision"] == SOURCE and meta["binaries"]["sheet-onset"] == SOLVER, "source or solver")
    runs = meta["runs"]
    keys = set(STOPS) | {"g2-axis-6", "g53-axis-6"}
    require({k for k in runs if k.startswith(("g2-", "g53-"))} == keys and len(runs) == 15, "inventory")
    cases = {}
    for key in sorted(keys):
        if key in STOPS:
            cases[key] = partial(key, runs[key], directory)
        else:
            name = key.split("-")[0]
            raw = o.packet(directory, key, runs[key], SOLVER, name, "axis", 6)
            cases[key], _ = o.read(raw, name, "axis", 6, SOLVER, None)
    return dict(binary=SOLVER, cases=cases, numerical=False, passed=False, transport=None)


if __name__ == "__main__":
    print(json.dumps(review(o.HERE/"rows"), indent=2, allow_nan=False, sort_keys=True))
