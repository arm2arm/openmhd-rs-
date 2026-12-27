"""Replay both Mach-two pressure laws with the same front and oscillation measurements."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import balance
import collision as original
import front
from collision import require


SOURCE = "f9d109ce463487e3e34c5379d74f702b318a72e4"
RESULTS = "88a44b23ca2076e8105da0f3e718284ed986ccaffe705439d59243cd48c5794d"
RECEIPTS = "359b4512e8065a88b7465a0a3ef7a121acd172352bf864128078dcdce51a7609"
LOG_K = 0.5*math.log((19/4)/(16/7)**(5/3))
VARIATION = 2*(57/20-3/5)


def load(path, pin=None):
    raw = path.read_bytes()
    require(pin is None or sha256(raw).hexdigest() == pin, "original collision archive")
    return json.loads(raw, object_pairs_hook=original.unique)


def oscillations(gas):
    def window(lo, hi):
        chosen = [g for g in gas if lo <= (g.x+g.end)/2 <= hi]
        require(len(chosen) >= 2, "missing spatial support")
        pressure = [g.p for g in chosen]
        return dict(count=len(chosen), minimum=min(pressure), maximum=max(pressure),
                    variation=math.fsum(abs(b-a) for a, b in zip(pressure, pressure[1:])),
                    max_abs_mean_velocity=max(abs(g.q) for g in chosen))

    central = window(5/16, 11/16)
    central["variation_error"] = central["variation"]-VARIATION
    return dict(central=central, plateau=window(7/16, 9/16))


def measure(raw, n, rate, *, strain):
    summary, frames = balance.read(raw, n, rate, strain=strain)
    steps = n*rate
    require(summary["passed"] and summary["steps"] == steps
            and summary["frames"] == 66 and summary["pairs"] == 33, "incomplete balance")
    fronts = front.measure(n, steps, frames)
    require(len(fronts["track"]) == 32 and set(fronts["l1"]) == set(original.FIELDS)
            and all(math.isfinite(x) and x >= 0 for x in fronts["l1"].values()), "profiles")
    final = front.cells(n, frames[steps])
    return dict(n=n, rate=rate, steps=steps, balance=summary, front=fronts,
                log_k_error=summary["signed"]["entropy_change"]-LOG_K, **oscillations(final))


def metrics(case):
    return dict(**case["front"]["l1"], cumulative_heat=case["balance"]["signed"]["cumulative_heat"],
                log_k_error=case["log_k_error"], central_variation=case["central"]["variation"],
                plateau_velocity=case["plateau"]["max_abs_mean_velocity"],
                plateau_range=case["plateau"]["maximum"]-case["plateau"]["minimum"],
                simultaneous=len(case["front"]["simultaneous_steps"]))


def changes(before, after):
    return {k: after[k]-v for k, v in before.items()}


def review(directory):
    baseline = load(HERE.parent/"results.json", RESULTS)
    old = load(HERE.parent/"rows"/"provenance.json", RECEIPTS)
    require(baseline["passed"] and old["revision"] == baseline["revision"], "local reference")
    meta = load(directory/"provenance.json")
    binary = original.inventory(meta, (p.name for p in directory.glob("*.txt.gz")))
    require(meta["revision"] == SOURCE and meta["runs"].keys() == original.CASES.keys(),
            "strain collision identity")
    cases, reference, differences = {}, {}, {}
    for key, (n, rate) in original.CASES.items():
        local = old["runs"][key]
        require(local["output_sha256"] == baseline["cases"][key]["output_sha256"], "reference digest")
        local_data = (HERE.parent/"rows"/(key+".txt.gz")).read_bytes()
        base = measure(original.packet(local_data, local, baseline["binary"], n, rate),
                       n, rate, strain=False)
        job = meta["runs"][key]
        require(job["group"] == "str27r" and job["name"] == f"om26-str27r-{key}.1", "workflow")
        raw = original.packet((directory/(key+".txt.gz")).read_bytes(), job, binary, n, rate,
                              strain=True)
        case = measure(raw, n, rate, strain=True)
        cases[key] = dict(case, archived_sha256=job["archived_sha256"],
                          output_sha256=job["output_sha256"])
        reference[key] = dict(central=base["central"], plateau=base["plateau"], metrics=metrics(base))
        differences[key] = changes(metrics(base), metrics(case))
    trend = original.diagnostics(cases)
    for axis in ("grid_changes", "clock_changes"):
        for row in trend[axis].values():
            row["metric_changes"] = changes(metrics(cases[row["coarse"]]), metrics(cases[row["fine"]]))
    return dict(revision=SOURCE, binary=binary, local_results_sha256=RESULTS, local=reference,
                strain_minus_local=differences, cases=cases, exact_log_k_change=LOG_K,
                exact_variation=VARIATION, **trend, passed=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    print(json.dumps(review(parser.parse_args().rows), indent=2, sort_keys=True, allow_nan=False))
