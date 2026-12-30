"""Cross-check a measured trajectory and every recorded solver stage."""
from hashlib import sha256
import json
import math
import re

from observe import RULES, clocks, require

SOLVER = "594ef6f5a17c1abff9925980e14e2a5d79c035dcdc7c94d7e396657ce2ceb118"
READERS = {"census.py": "fc1f0417d95b135c17be2499d881c318628c961ec62d43363242e092f7ed7ae3",
           "observe.py": "e8f5ccf271d17fadd4e30780486fc07b2d105e06b3dadbdfbb4d2d3a98acda8a"}
EXEC = "moving3::frozen_tube::faces::recovery::common::zones::rim::coupled::"
SEED = {16: "228bfd6d4d18a4955f9e02dff85508a7ec1802fc32fa94ac2ae482f764de8a0d",
        32: "a214fa6aaa4714e68c169c0c25f76949830c14dcd113fb2a5c3cdaf961a2540d"}
FINAL = {16: "159a1d8c363d160bd8d4b9062a461ac81ffaaf5667d34ecc8156b175953c3334",
         32: "01197c0021d71f6ed003b3e8959e04d39723ca4e85b755b4b032cbba8fb2578b"}


def arguments(mode, n, rule, reference):
    if mode == "track":
        cmd = (f"PAIR_N={n} PAIR_RULE={rule} ./solver --ignored --exact {EXEC}track --nocapture"
               " && xz -T1 -2 -c history.bin > history.bin.xz && sha256sum history.bin.xz")
        seconds = "3600"
    else:
        cmd = reference["pressure"+str(n)]["args"][-1]
        if rule == "interface":
            cmd = cmd.split(" && python3 -B census.py")[0].replace("PAIR_RULE=pressure",
                                                                   "PAIR_RULE=interface")
        seconds = "900"
    return ["timeout", seconds, "bash", "-ec", cmd+f" && python3 -B observe.py {mode} {n} {rule}"]


def lines(log, key):
    # libtest may print its status prefix on the first observation line.
    log = re.sub(r"^test [^ ]+ \.\.\. ", "", log, flags=re.M)
    return [s[len(key)+1:] for s in log.splitlines() if s.startswith(key+" ")]


def payload(log, key):
    value, = lines(log, key)
    return json.loads(value)


def budgets(row):
    exchange, mean, density, pressure, solve, *budget = row
    require(len(budget) == 5 and all(map(math.isfinite, row)) and
            0 <= exchange <= 1e-11 and 0 <= mean <= 1e-9 and 0 <= solve <= 1e-9
            and min(density, pressure) > 0 and max(map(abs, budget)) <= 1e-10, "stage limit")


def stage_data(n, mode, rule, log, rows, series):
    first, end = (0, 4*n) if mode == "track" else (11*n//16, 13*n//16)
    count = 2*(end-first)
    checks, fluxes, marks = (lines(log, k) for k in ("CHECK", "FLUX", "SENSOR"))
    sensing = rule in ("pressure", "interface")
    require(len(checks) == len(fluxes) == count and len(marks) == (count if sensing else 0)
            and not (sensing and lines(log, "RIM")), "stage inventory")
    tests, cfl, selected, changed = [], [], [], []
    saved = {r["step"]: r for r in rows}
    for i, (check, flux) in enumerate(zip(checks, fluxes)):
        values = list(map(float, check.split()))
        budgets(values)
        tests.append(values)
        hits, diff, frac, key = flux.split()
        hits, diff, frac = int(hits), int(diff), float(frac)
        require(0 <= diff <= hits <= 6*n**3 and 0 < frac <= 1 and
                re.fullmatch("[0-9a-f]{64}", key), "flux")
        selected.append(hits)
        changed.append(diff)
        cfl.append(frac)
        if not sensing:
            require(hits == (0 if rule == "drift" else 6*n**3), "control selections")
            continue
        pop, mark, field = marks[i].split()
        require(0 <= int(pop) <= 2*n**3 and 3*int(pop) <= hits <= 6*int(pop) and
                all(re.fullmatch("[0-9a-f]{64}", h) for h in (mark, field)), "decision count")
        step = first+i//2
        if i % 2 == 0:
            if mode == "track":
                require(field == series[step][-1], "opening field")
            if step in saved:
                active = saved[step]["mask"]
                require([active["marked"], active["marks"], active["selected"],
                         saved[step]["field"]] == [int(pop), mark, hits, field], "opening mask")
    return dict(count=count, selected=sum(selected), changed=sum(changed),
                max_cfl=max(cfl), max_exchange=max(x[0] for x in tests),
                max_mean=max(x[1] for x in tests), max_solve=max(x[4] for x in tests),
                min_density=min(x[2] for x in tests), min_pressure=min(x[3] for x in tests),
                max_budget=[max(abs(x[j]) for x in tests) for j in range(5, 10)])


def trajectory(job, n, rule, mode, reference):
    short = mode == "short"
    require(rule in (("pressure", "interface") if short else RULES), "rule")
    inputs = reference["pressure"+str(n)]["inputs"].copy() if short else {}
    inputs.update(READERS, solver=SOLVER)
    log = job["progress"]
    test = EXEC+("coupled" if short else "track")
    require(job["inputs"] == inputs and job["args"] == arguments(mode, n, rule, reference)
            and job["cpu"] == job["threads"] == 4 and job["memory"] == "16Gi"
            and "test "+test+" ..." in log and "1 passed; 0 failed" in log
            and "status 0" in job["receipt"] and sha256(log.encode()).hexdigest() ==
            job["output_sha256"] and job["output_sha256"]+"  progress" in job["receipt"],
            "job identity")
    name = "coupled" if short else "history"
    archive, = re.findall(r"^([0-9a-f]{64})  "+name+r"\.bin\.xz$", log, re.M)
    raw = payload(log, "SCAN")
    steps = clocks(n, mode)
    rows = raw["rows"]
    require((raw["n"], raw["mode"], raw["rule"]) == (n, mode, rule)
            and [r["step"] for r in rows] == steps and rows[0]["coupled"] == SEED[n],
            "row identity")
    series = []
    if short:
        old = reference["pressure"+str(n)]["progress"]
        require("INPUT "+inputs["input.bin"] in log and lines(log, "START") == lines(old, "START")
                and payload(log, "COUPLED")["rows"][:2] == payload(old, "COUPLED")["rows"][:2]
                and [r["frame"] for r in rows] ==
                [r["digest"] for r in payload(log, "COUPLED")["rows"]], "short history")
        if rule == "pressure":
            for k in ("SENSOR", "FLUX", "ENDPOINT", "CHECK", "CENSUS", "COUPLED"):
                require(lines(log, k) == lines(old, k), "pressure "+k)
            require(archive+"  coupled.bin.xz" in old, "old archive")
    else:
        for i, line in enumerate(lines(log, "CURVE")):
            j, power, axial, mean, field = line.split()
            values = [float(power)/raw["b2"], float(axial)/math.sqrt(raw["b2"]), float(mean)/.001]
            require(i == int(j) and all(0 <= v < math.inf for v in values)
                    and values[2] <= 1e-9 and re.fullmatch("[0-9a-f]{64}", field), "curve clock")
            series.append([*values, field])
        require(len(series) == 4*n+1, "incomplete history")
    summary = stage_data(n, mode, rule, log, rows, series)
    endpoints = [s.split() for s in lines(log, "ENDPOINT")]
    require([int(s) for s, _ in endpoints] == (steps[1:] if short else steps), "saved clocks")
    for row, (_, value) in zip(rows[int(short):], endpoints):
        row["translation"] = float(value)
        require(0 <= row["translation"] < math.inf and 0 <= row["pressure_error"] <= 1e-12
                and all(abs(x) <= 1e-10 for x in row["budget"]) and 0 <= row["mean"] <= 1e-9
                and len(row["divergence_rms"]) == 3 and
                all(0 <= x < math.inf for x in row["divergence_rms"]), "saved state")
    if short:
        error = 0.
    else:
        error = abs(rows[-1]["translation"]-rows[-1]["translated"])
        for row in rows:
            a, b, m, key = series[row["step"]]
            require(key == row["field"], "saved curl")
            error = max(error, abs(a-row["energy"]), abs(b-row["axial"]), abs(m-row["mean"]))
        require(error <= 1e-10, "direct measurements")
        if rule == "drift":
            previous = payload(reference["drift"+str(n)]["progress"], "COUPLED")["rows"]
            archived = {r["step"]: r["digest"] for r in previous}
            require(all(r["frame"] == archived[r["step"]] for r in rows[:4]) and
                    rows[-1]["coupled"] == FINAL[n], "drift controls")
    return dict(archive=archive, stages=summary, frames=rows, error=error,
                curve=[r[:2] for r in series])
