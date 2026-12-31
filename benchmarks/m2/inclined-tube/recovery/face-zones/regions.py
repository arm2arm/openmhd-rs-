"""Audit masked Riemann inputs and compare conditional responses over ticks 11–12."""
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "reversal"))
from bracket import contrast
from records import (BANDS, METRICS, TOL, add_emf, checked, parse_interval, profile,
                     require, rows, windows)


GRID_REPORT = "6058a7cf4dbc9a14e6a02421ef3f876a5eb7a8fd0e9e992a277f0e699630b639"
LL_RECORDS = "4a27da55e1815c7377b4fcf3c009d9595082080a1bdc71bcafcb9fb0c1823a37"
MASKS = ("core", "rim", "exterior", "outer")
RULES = ("drift", "local", "partial")


def census(n, tick=11):
    """Count +x,+y,+z faces independently using transverse integer phases."""
    t = tick/1024
    counts = [0]*4
    for axis in range(3):
        for j in range(n):
            v = (j+.5+.5*(axis == 1))/n-t
            for phase in range(2*n):
                u = (phase+1.5+(axis == 0)+.5*(axis == 2))/(2*n)-2*t
                r = math.hypot((u-round(u))*2/math.sqrt(5), v-round(v))
                counts[sum(r >= c for c in (1/16, .3-1/16, .3+1/16))] += n
    require(sum(counts) == 6*n**3, "missing canonical face")
    return counts


def inventory(text, counts, choice):
    a, b, rim, exterior = counts
    active = dict(core=a+b, rim=rim, exterior=exterior, outer=rim+exterior)[choice]
    require(rows(text, "FACES ") == [list(map(str, [*counts, active]))], "face census")
    changed = rows(text, "DISTINCT ")
    require(len(changed) == 2, "missing stage")
    stages = []
    for i, tokens in enumerate(changed):
        stage, unselected, selected = map(int, tokens)
        require(i == stage and 0 <= selected <= active and
                0 <= unselected <= sum(counts)-active, "distinct faces")
        stages.append([unselected, selected])
    return dict(selected=active, distinct=stages)


def control(text, prior):
    """Every original Drift and Local output line, including hashes, must match."""
    def reference(lines):
        return [s for s in lines.splitlines() if s.startswith(("STATE ", "GAS ")) or
                re.match(r"^(RULE|EMF|NATIVE|ZONE) (drift|local) ", s)]
    saved = reference(prior)
    require(len(saved) == 17 and reference(text) == saved, "archived controls")


def digest_matches(job, choice, n, k, row, after):
    text = job["progress"]
    require(f"PAIR_N={n} PAIR_STEP={k} FACE_ZONE={choice} " in job["args"][-1]
            and sha256(text.encode()).hexdigest() == job["output_sha256"]
            and "1 passed; 0 failed" in text and "status 0" in job["receipt"], "workflow")
    require(job["inputs"]["input.bin"] == row["sha256"]
            and rows(text, "MASK ") == [[choice, row["sha256"]]]
            and rows(text, "NEXT ") == [[after["sha256"]]], "paired frame")


def mesh(witness, jobs, archive):
    n = witness["n"]
    frames = {row["step"]: row for row in witness["frames"]}
    counts = census(n)
    trials = {key: {} for key in MASKS}
    samples = {}
    for step in windows(n, 11):
        prior, = re.findall(rf"^INTERVAL {step}\n(.*?)^END_INTERVAL$", archive, re.M | re.S)
        row, after = frames[step], frames[step+1]
        state = row["fields"]["local"]
        stats = {}
        for choice in MASKS:
            job = jobs[f"n{n}-s{step}-{choice}"]
            digest_matches(job, choice, n, step, row, after)
            text = job["progress"]
            control(text, prior)
            stats[choice] = inventory(text, counts, choice)
            data = add_emf(parse_interval(text, n, step, witness["initial_b2"],
                           dict(state, t=step/(64*n)), "local", RULES), text)
            profile(data, text, witness, 11, state)
            require(data["field_digest"] == state["digest"] and
                    data["rules"]["local"]["native"]["final"] ==
                    after["fields"]["local"]["digest"], "Local input or endpoint")
            trials[choice][step] = data
        for stage in range(2):
            changed = [stats[m]["distinct"][stage] for m in MASKS]
            total = sum(changed[0])
            require(all(sum(row) == total for row in changed)
                    and sum(row[1] for row in changed[:3]) == total
                    and changed[-1][1] == changed[0][0], "mask partition")
        samples[step] = stats
    return dict(n=n, faces=counts, intervals=samples), trials


def differences(v):
    ref = v["local"]
    effects = {k: x-ref for k, x in v.items() if k != "local"}
    interaction = effects["outer"]-effects["rim"]-effects["exterior"]
    complementary = effects["drift"]-effects["outer"]-effects["core"]
    require(abs(sum(effects[k] for k in MASKS[:3])+interaction+complementary
                -effects["drift"]) <= TOL, "partition closure")
    return dict(effects=effects, rim_exterior=interaction, core_outer=complementary)


def summarize(budgets):
    def terms(data):
        return {key: differences({k: row[key] for k, row in data.items()})
                for key in data["local"]}
    all_terms = {m: terms({k: d[m] for k, d in budgets.items()}) for m in METRICS}
    zones = {m: terms({k: d["regions"][m] for k, d in budgets.items()}) for m in BANDS}
    return dict(regions=zones, **all_terms)


def comparison(jobs):
    previous = json.loads(checked("prior.json", GRID_REPORT))
    records = json.loads(checked("ll.json", LL_RECORDS))
    require(len(jobs) == len({j["name"] for j in jobs.values()}) == 12 and
            len({j["inputs"]["solver"] for j in jobs.values()}) == 1, "workflow inventory")
    grids = [mesh(g, jobs, records[f'n{g["n"]}-ll']["progress"]) for g in previous["grids"]]
    (lo, coarse), (hi, fine) = grids
    budgets = {k: contrast(coarse, fine, 11, k, "partial") for k in MASKS}
    for ref in RULES[:2]:
        budgets[ref] = contrast(coarse, fine, 11, MASKS[0], ref)
        require(budgets[ref] == previous["windows"][1]["pairs"]["ll"][ref],
                "reference budget changed")
    probes = [data for _, mesh_data in grids for values in mesh_data.values()
              for data in values.values()]
    rules = [data["rules"]["partial"] for data in probes]
    checks = {k: max(r["checks"][k] for r in rules) for k in rules[0]["checks"]}
    checks["archive"] = max(v["archive_error"] for v in probes)
    checks["native_fourier"] = max(r["native"]["prediction_error"] for r in rules)
    checks["native_difference"] = max(r["native"]["final_difference"] for r in rules)
    checks["divergence_rms"] = [max(r["divergence_rms"][i] for r in rules) for i in range(3)]
    return dict(grids=[lo, hi], maxima=checks, budgets=budgets, response=summarize(budgets))


if __name__ == "__main__":
    print(json.dumps(comparison(json.loads(Path("measurements.json").read_bytes())),
                     indent=2, sort_keys=True, allow_nan=False))
