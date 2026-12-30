"""Common-predictor Figure 15 comparison using independently checked pair files."""
from hashlib import sha256
import json
import lzma
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "phase"))
from extract import SCALE, PIN, binary, checked, require

RULES = ("drift", "local", "jump")
TERMS = ("face", "projection", "screen", "net")
STATES = ("target", "nonnull", "projected", "final")
CLOCKS = ("initial", "endpoint")
METRICS = ("energy", "axial", "translation")
TOL = 1e-10


def numbers(tokens, count):
    values = list(map(float, tokens))
    require(len(values) == count and all(0 <= x < math.inf for x in values), "diagnostic values")
    return values


def scaled(values, b2):
    energy, axis, mean, translation = values
    require(mean <= 1e-9*SCALE, "mean field")
    return dict(energy=energy/b2, axial=axis/math.sqrt(b2),
                mean_over_scale=mean/SCALE, translation=translation)


def split(prior, target, projected, result, dt):
    require(dt > 0, "clock")
    values = [(target-prior)/dt, (projected-target)/dt,
              (result-projected)/dt, (result-prior)/dt]
    require(abs(sum(values[:3])-values[3])*dt < TOL, "changes")
    return dict(zip(TERMS, values))


def rule(tokens, old, dt, b2, names=RULES):
    require(len(tokens) == 40 and tokens[0] in names and
            all(re.fullmatch("[0-9a-f]{64}", s) for s in tokens[1:6]), "face record")
    hashes = dict(zip(("opening_flux", "predictor_flux", "target", "raw", "final"), tokens[1:6]))
    v = numbers(tokens[6:], 34)
    change, gap, null, longitudinal, supported = [x/math.sqrt(b2) for x in v[:5]]
    require(change > 0 and abs(math.hypot(gap, supported)-change) <= TOL and
            abs(math.hypot(null, longitudinal)-gap) <= TOL, "target norms")
    check = dict(fourier=max(v[5:7]), exchange=max(v[7:9]), solve=max(v[9:11]),
                 pressure=max(v[11:13]), cfl=max(v[13:15]))
    require(check["fourier"] <= TOL and check["exchange"] <= 1e-11
            and check["solve"] <= 1e-9 and check["pressure"] <= 1e-12
            and min(v[13:15]) > 0 and check["cfl"] <= 1, "stage checks")
    fields = {k: scaled(v[j:j+4], b2) for k, j in zip(STATES, range(18, 34, 4))}
    t, n, p, y = [fields[key] for key in STATES]
    closure = max(abs(t["energy"]-n["energy"]-null**2),
                  abs(n["energy"]-p["energy"]-longitudinal**2),
                  abs(t["energy"]-p["energy"]-gap**2))
    require(closure <= TOL, "independent energy identity")
    rates = {k: split(old[k], t[k], p[k], y[k], dt) for k in METRICS}
    return dict(hashes=hashes, norms=dict(change=change, unsupported=gap, supported=supported,
                                         null=null, longitudinal=longitudinal,
                                         fraction=gap/change, unsupported_rate=gap/dt),
                fields=fields, rates=rates, divergence_rms=v[15:18],
                checks=dict(check, energy_identity=closure))


def native(tokens, key, common, anchor="local"):
    require(len(tokens) == 8 and tokens[0] == key
            and all(re.fullmatch("[0-9a-f]{64}", s) for s in tokens[1:3]), "native row")
    raw, final, prediction, residual, solve = numbers(tokens[3:], 5)
    require(max(prediction, residual) <= TOL and solve <= 1e-9, "native agreement")
    if key == anchor:
        require(tokens[1] == common and raw == 0 and final <= TOL, anchor.title()+" identity")
    return dict(raw=tokens[1], final=tokens[2], raw_difference=raw, final_difference=final,
                prediction_error=prediction, raw_residual=residual, solve=solve)


def rows(text, prefix):
    return [line.split(prefix, 1)[1].split() for line in text.splitlines() if prefix in line]


def parse_case(job, n, step, b2, expected, anchor):
    """Validate the common predictor and each rule before checking archive-specific hashes."""
    text = job["progress"]
    require(sha256(text.encode()).hexdigest() == job["output_sha256"]
            and "1 passed; 0 failed" in text and "status 0" in job["receipt"]
            and f"PAIR_N={n} PAIR_STEP={step} " in job["args"][-1], "job status")
    require("translation" in expected, "saved translation")
    return parse_interval(text, n, step, b2, expected, anchor)


def parse_interval(text, n, step, b2, expected, anchor, names=RULES):
    """Parse one native interval after the enclosing workflow has been authenticated."""
    require(anchor in ("drift", "local") or (anchor == "partial" and anchor in names),
            "predictor rule")
    state, = rows(text, "STATE ")
    require(len(state) == 8 and int(state[0]) == n and re.fullmatch("[a-f0-9]{64}", state[3]),
            "input row")
    t, dt = numbers(state[1:3], 2)
    require(dt == 1/(64*n) and t == expected["t"] == step*dt, "wrong clock")
    old = scaled(numbers(state[4:], 4), b2)
    # Intermediate frames archive no shifted-seed error. Adjacent steps
    # can instead check it against the preceding native endpoint.
    keys = ("energy", "axial", "mean_over_scale")
    if "translation" in expected:
        keys += ("translation",)
    discrepancy = max(abs(old[k]-expected[k]) for k in keys)
    require(discrepancy <= TOL, "prior state")
    gas = [numbers(s, 3) for s in rows(text, "GAS ")]
    require(len(gas) == 2 and all(min(x[:2]) > 0 and x[2] <= 1e-9 for x in gas), "gas stages")
    records = rows(text, "RULE ")
    require(tuple(s[0] for s in records) == names, "treatment inventory")
    parsed = {row[0]: rule(row, old, dt, b2, names) for row in records}
    hashes = [c["hashes"] for c in parsed.values()]
    require(len({h["raw"] for h in hashes}) == 1 and len({h["target"] for h in hashes}) == 3,
            "shared raw curl or repeated target")
    native_rows = rows(text, "NATIVE ")
    require(len(native_rows) == len(names), "native inventory")
    for tokens, key in zip(native_rows, names):
        parsed[key]["native"] = native(tokens, key, parsed[anchor]["hashes"]["raw"], anchor)
    return dict(t=t, dt=dt, initial_b2=b2, field_digest=state[3], prior=old, gas=gas,
                archive_error=discrepancy, rules=parsed)


def read_case(job, n, step, b2, expected, first, final_hash):
    data = parse_case(job, n, step, b2, expected, "local")
    if step:
        require(data["field_digest"] == final_hash, "archived final curl")
    else:
        local = data["rules"]["local"]
        require([local["hashes"]["target"], local["hashes"]["raw"], local["native"]["final"]]
                == first, "first Local step")
    return data


def mesh(n, jobs):
    ref = json.loads(checked(f"report{n}.json", PIN[f"local{n}"]))
    record = ref["run"] if n == 32 else ref["runs"]["local"]
    hashes = record["files"]
    raw = lzma.decompress(checked(f"pairs{n}.xz", hashes["pairs.bin.xz"]))
    b2, err, last = binary(raw, n, "local", ref["frames"], record["checks"]["frame_hashes"])
    log = lzma.decompress(checked(f"recovery{n}.xz", hashes["recovery.txt.xz"])).decode().splitlines()
    require(len(log) == 4*n+1 and log[-1].split()[3] == last, "archive length")
    first = log[1].split()[1:4]
    data = {}
    for j, label in enumerate(CLOCKS):
        step = 4*n*j
        job = jobs[f"n{n}-s{step}"]
        require(job["inputs"]["pairs.bin.xz"] == hashes["pairs.bin.xz"], "archive mismatch")
        data[label] = read_case(job, n, step, b2, ref["frames"]["local"][j], first, last)
    return dict(data, frame_error=err)


def comparison(jobs):
    require(len(jobs) == 4 and len({r["name"] for r in jobs.values()}) == 4 and
            len({r["inputs"]["solver"] for r in jobs.values()}) == 1, "history jobs")
    coarse, fine = [mesh(n, jobs) for n in (16, 32)]
    changes = {}
    for clock in CLOCKS:
        by_rule = {}
        for name in RULES:
            a, b = [m[clock]["rules"][name] for m in (coarse, fine)]
            def contrast(key):
                return {k: b["rates"][key][k]-a["rates"][key][k] for k in TERMS}
            by_rule[name] = {key: contrast(key) for key in METRICS}
        changes[clock] = by_rule
    return dict(coarse=coarse, fine=fine, fine_minus_coarse_rates=changes)


if __name__ == "__main__":
    print(json.dumps(comparison(json.loads(Path("measurements.json").read_bytes())),
                     indent=2, sort_keys=True, allow_nan=False))
