"""Verify the stored time series and report rates and masses for both runs."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path


HERE = Path(__file__).resolve().parent
MSUN_KG = 1.3271244e20 / 6.67430e-11
SN_J_PER_KG = (0.1 / 0.9 * 1.380649e-23 * 1e8 * (2 * 0.76 + 0.75 * 0.24)
               / ((5 / 3 - 1) * 1.67262192595e-27))
STEP_YR = 5e6
END_MYR = 200
TIMES = list(range(0, END_MYR + 1, 5))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def table(path):
    with path.open() as stream:
        return [{k: float(v) for k, v in row.items()}
                for row in csv.DictReader(stream, delimiter="\t")]


def relative(a, b):
    return abs(a - b) / abs(b) if b else (0.0 if a == 0 else math.inf)


def load(path):
    receipt = json.loads((path / "run.json").read_text())
    require(receipt["complete"] and receipt["myr"] == END_MYR, "incomplete run")
    for filename in ("history.tsv", "feedback.tsv", "flow.jsonl"):
        require(sha(path / filename) == receipt["hashes"][filename], filename)
    require(sha(HERE / "measure.py") == receipt["scripts"]["measure.py"], "measurement code")
    require(sha(HERE / "run.py") == receipt["scripts"]["run.py"], "run code")
    h = table(path / "history.tsv")
    f = table(path / "feedback.tsv")
    flow = [json.loads(line) for line in (path / "flow.jsonl").read_text().splitlines()]
    require(len(h) == len(f) == len(flow) == len(TIMES), "wrong number of samples")
    require(receipt["hashes"]["restart.bin"] == flow[-1]["state_sha256"], "final checkpoint")
    wind = receipt["case"] == "wind"
    for i, (a, b, q) in enumerate(zip(h, f, flow)):
        require(all(math.isfinite(x) for x in (*a.values(), *b.values())), "nonfinite sample")
        require(a["gyr"] == b["gyr"] == TIMES[i] / 1000 and q["myr"] == TIMES[i], "time")
        require(a["steps"] == b["steps"] == q["steps"], "step")
        require(a["cells"] == q["cells"] and a["refused"] == q["refused"], "history")
        require(b["expected_locked_msun"] == q["expected_msun"], "expected mass")
        require(b["drawn_msun"] == q["drawn_msun"], "drawn mass")
        require(relative(q["young_msun"], q["drawn_msun"]) < 1e-10, "stellar mass")
        for key, name in (("sfr", "expected_msun"), ("sfr_drawn", "drawn_msun")):
            rate = (q[name] - flow[max(i - 1, 0)][name]) / STEP_YR
            require(rate >= 0 and abs(rate - a[key]) < 0.000051, key)
        if wind:
            w = q["wind"]
            require((b["wind_fraction"], b["wind_loading"]) == (0.25, 2), "wind parameters")
            require(b["credited_j"] == w["earned"] and b["spent_j"] == w["spent"], "energy")
            require(w["events"] == b["events"], "events")
            require(relative(w["pending"], b["pending_j"]) < 1e-10, "local balances")
            require(relative(w["launched_kg"], b["launched_msun"] * MSUN_KG) < 1e-10, "launch")
        else:
            require("wind" not in q and all(b[k] == 0 for k in (
                "wind_fraction", "wind_loading", "events", "credited_j", "pending_j",
                "spent_j", "launched_msun")), "wind in control")
    return receipt, h, f, flow


def flux(samples):
    """Trapezoid integral of rates. Matched crossings are per-interval increments."""
    result = dict(min_cells=min(x["cells"] for x in samples))
    for k in ("out", "inward", "unbound_out"):
        rates = [x[k] for x in samples]
        require(all(math.isfinite(x) and x >= 0 for x in rates), k)
        total = STEP_YR * math.fsum((a + b) / 2 for a, b in zip(rates, rates[1:]))
        result[k + "_msun"] = total
        result[k + "_msun_yr"] = total / (END_MYR * 1e6)
    if "crossings" in samples[0]:
        result.update(
            peak_unbound_outside_msun=max(x["unbound_outside"] for x in samples),
            end_unbound_outside_msun=samples[-1]["unbound_outside"],
            max_outward_speed_over_escape=max(x["max_speed_ratio"] for x in samples),
            crossing_count=sum(x["crossings"] for x in samples),
            crossing_msun=math.fsum(x["crossed_mass"] for x in samples),
        )
    return result


def summarize(run):
    meta, h, f, rows = run
    start, end = rows[0], rows[-1]
    result = dict(
        steps=end["steps"], cells=end["cells"], refused=end["refused"],
        split=end["split"], merged=end["merged"], repeated=int(h[-1]["repeated"]),
        threshold_kg_m3=f[0]["threshold_kg_m3"],
        expected_msun=end["expected_msun"], drawn_msun=end["drawn_msun"],
        mean_sfr_msun_yr=end["expected_msun"] / (END_MYR * 1e6),
        mean_drawn_msun_yr=end["drawn_msun"] / (END_MYR * 1e6),
        mean_sfr_per_50_myr=[(rows[i]["expected_msun"] - rows[i - 10]["expected_msun"])
                             / 5e7 for i in range(10, len(rows), 10)],
        final_sfr_msun_yr=f[-1]["sfr_instant_msun_yr"],
        launched_msun=f[-1]["launched_msun"], events=int(f[-1]["events"]),
        launch_loading=f[-1]["launched_msun"] / end["expected_msun"],
        max_mass_drift=max(relative(q["gas_msun"] + q["young_msun"], start["gas_msun"])
                           for q in rows),
        max_corrected_energy_drift=max(relative(a["budget"], h[0]["budget"]) for a in h),
        peak_outward_unbound_msun=max(q["outward_unbound"] for q in rows),
        final_outward_unbound_msun=end["outward_unbound"],
        shells={r: flux([q["shells"][r] for q in rows]) for r in ("20", "200")},
        slab=flux([q["slab"] for q in rows]),
    )
    if meta["case"] == "wind":
        result.update(
            first_sample_with_launch_myr=next((q["myr"] for q in rows if q["wind"]["events"]), None),
            spent_j=end["wind"]["spent"], earned_j=end["wind"]["earned"],
            pending_j=end["wind"]["pending"],
            max_credit_error=max(relative(q["expected_msun"] * MSUN_KG * 0.25 * SN_J_PER_KG,
                                          q["wind"]["earned"]) for q in rows),
            max_carry_error=max(relative(q["wind"]["pending"] + q["wind"]["spent"],
                                         q["wind"]["earned"]) for q in rows),
            max_launch_cost_error=max(relative(q["wind"]["launched_kg"] * 0.25 * SN_J_PER_KG / 2,
                                               q["wind"]["spent"]) for q in rows),
        )
    return result


def read_both(directory):
    runs = {c: load(directory / c) for c in ("wind", "control")}
    wind, control = runs.values()
    for c, run in runs.items():
        require(run[0]["case"] == c, "wrong case")
    require(wind[0]["binary"] == control[0]["binary"], "different binary")
    require(wind[3][0]["matter_sha256"] == control[3][0]["matter_sha256"], "initial matter")
    return runs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=Path, default=HERE / "rows")
    args = parser.parse_args()
    measured = {case: summarize(run) for case, run in read_both(args.rows).items()}
    print(json.dumps(measured, allow_nan=False, indent=2))
