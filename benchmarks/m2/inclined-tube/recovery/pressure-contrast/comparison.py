"""Audit the state-only rule against six frozen control trajectories."""
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

sys.path.append(str(Path(__file__).resolve().parent.parent/"rim-coupled"))
from feedback import RULES, TICKS, effects, entries, require, verified

SOLVER = "09b092b74ae6374f7465930cf48b229e83b4197b2e6deca824fd899d135a11dd"
CENSUS = "fc1f0417d95b135c17be2499d881c318628c961ec62d43363242e092f7ed7ae3"


def content(log, key):
    line, = re.findall("^"+key+" (.*)$", log, re.M)
    return json.loads(line)


def identity(job, reference, n, pressure):
    command = reference["args"].copy()
    inputs = dict(reference["inputs"], solver=SOLVER)
    if pressure:
        command[-1] = (command[-1].replace("PAIR_RULE=local", "PAIR_RULE=pressure")
                       + f" && python3 -B census.py {n}")
        inputs["census.py"] = CENSUS
    log = job["progress"]
    require(job["args"] == command and job["inputs"] == inputs and
            job["cpu"] == job["threads"] == 4 and job["memory"] == "16Gi" and
            "INPUT "+inputs["input.bin"] in log and "1 passed; 0 failed" in log and
            "status 0" in job["receipt"] and
            sha256(log.encode()).hexdigest() == job["output_sha256"], "job identity")
    return log


def control(log):
    """Exclude elapsed timings while keeping every flux and frame digest."""
    keys = ("START ", "ENDPOINT ", "FLUX ", "CHECK ", "RIM ", "COUPLED ")
    return [s.rsplit(" ", 1)[0] if s.startswith("RIM ") else s for s in log.splitlines()
            if s.startswith(keys) or s.endswith("  coupled.bin.xz")]


def opening(row, census, stage, rim):
    require(census["frame"] == row["digest"] and census["step"] == row["step"] and
            stage["field"] == row["field"]["digest"] and
            census["marked"] == stage["marked"] and census["digest"] == stage["marks"] and
            census["selected"] == stage["selected"] and census["geometric"] == rim and
            0 <= census["both"] <= min(rim, stage["selected"]), "opening mask")


def stages(log, n, frames, rim):
    checks, fluxes, marks = (entries(log, k) for k in ("CHECK", "FLUX", "SENSOR"))
    census = content(log, "CENSUS")
    require(len(checks) == len(fluxes) == len(marks) == 2*len(census) == 4*n//16
            and not entries(log, "RIM"), "stage inventory")
    trials = []
    for i, (check, flux, mark) in enumerate(zip(checks, fluxes, marks)):
        error, mean, density, pressure, solve, *budget = map(float, check)
        require(len(budget) == 5 and all(map(math.isfinite, map(float, check))) and
                0 <= error <= 1e-11 and 0 <= mean <= 1e-9 and 0 <= solve <= 1e-9 and
                min(density, pressure) > 0 and max(map(abs, budget)) <= 1e-10, "stage budgets")
        selected, changed, fraction, digest = flux
        count, flags, field = mark
        require(0 <= int(count) <= 2*n**3 and 0 <= int(changed) <= int(selected) <= 6*n**3
                and 3*int(count) <= int(selected) <= 6*int(count) and 0 < float(fraction) <= 1 and
                all(re.fullmatch("[0-9a-f]{64}", s) for s in (flags, field, digest)), "face data")
        stage = dict(exchange=error, mean=mean, density=density, pressure=pressure, solve=solve,
                     budget=budget, cfl=float(fraction), changed=int(changed), selected=int(selected),
                     face_digest=digest, marked=int(count), marks=flags, field=field)
        if i % 2 == 0:
            opening(frames[i//2], census[i//2], stage, rim[i]["selected"])
        trials.append(stage)
    return dict(stages=trials, openings=census)


def observe(log, n, grid, original):
    archive, = re.findall(r"^([0-9a-f]{64})  coupled.bin.xz$", log, re.M)
    data = content(log, "COUPLED")
    local = content(original, "COUPLED")
    rows = data["rows"]
    require(data["n"] == n and data["initial_b2"] == local["initial_b2"]
            and rows[:2] == local["rows"][:2] and entries(log, "START") == entries(original, "START")
            and [r["step"] for r in rows] == [r["step"] for r in local["rows"]], "initial state")
    frames = rows[1:]
    endpoints = entries(log, "ENDPOINT")
    require([int(step) for step, value in endpoints] == [r["step"] for r in frames], "clock")
    for row, (_, value) in zip(frames, endpoints):
        field = row["field"]
        field["translation"] = float(value)
        require(0 <= row["pressure_error"] <= 1e-12 and max(map(abs, row["budget"])) <= 1e-10 and
                0 <= field["mean_over_scale"] <= 1e-9 and len(field["divergence_rms"]) == 3 and
                all(0 <= x and math.isfinite(x) for x in [field["energy"], field["axial"],
                    field["translation"], *field["divergence_rms"]]), "frame")
    require(frames[0] == grid["trials"]["local"]["frames"][0], "initial translation")
    return dict(archive=archive, frames=frames,
                **stages(log, n, frames, grid["trials"]["rim"]["stages"]))


def compare():
    original = verified("original.json",
        "e00ad5e10e162200f8f07b5d49a418f9f0a0b65b6ec8f34660838a09c5d187e2")
    prior = verified("prior.json",
        "be40eabc8be66aa1028d28d05bf519787e1b5f1e861929b661991948996d8f63")
    jobs = json.loads(Path("measurements.json").read_bytes())
    require(len(jobs) == len({j["name"] for j in jobs.values()}) == 8, "eight distinct workflows")
    grids = {}
    for n in (16, 32):
        grid = prior["grids"][str(n)]
        for rule in RULES:
            key = rule+str(n)
            log = identity(jobs[key], original[key], n, False)
            require(control(log) == control(original[key]["progress"]), key+" changed")
        ref = original["local"+str(n)]
        pressure = identity(jobs["pressure"+str(n)], ref, n, True)
        result = observe(pressure, n, grid, ref["progress"])
        windows = {}
        for j in TICKS:
            current = result["frames"][(j-11)*n//16]
            before = grid["windows"][str(j)]["metrics"]
            field = current["field"]
            diff = {rule: effects(field, before[rule]) for rule in RULES}
            windows[j] = dict(metrics=dict(before, pressure=field), pressure_minus=diff,
                              gas_changed=current["gas"] != grid["trials"]["local"]["frames"][
                                  (j-11)*n//16]["gas"])
        grids[n] = dict(result, windows=windows)
    series = {}
    for rule in (*RULES, "pressure"):
        values = [grids[32]["windows"][j]["metrics"][rule]["axial"] -
                  grids[16]["windows"][j]["metrics"][rule]["axial"] for j in TICKS]
        changes = [y-x for x, y in zip(values, values[1:])]
        series[rule] = dict(axial=values, changes=changes,
                            positive_endpoints=all(v > 0 for v in values[1:]),
                            positive_changes=all(v > 0 for v in changes))
    return dict(grids=grids, series=series)


if __name__ == "__main__":
    print(json.dumps(compare(), sort_keys=True, indent=2, allow_nan=False))
