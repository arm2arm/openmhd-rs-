"""Exploratory decomposition after the paired test. Work in physical mass units."""
from hashlib import sha256
import json
from math import fsum, isclose, sqrt
from pathlib import Path

from reduce import KEYS, RULES, digest, need

# Simulation mass is 10^10 solar masses/h, stellar outputs in million solar masses.
UNIT = 1e4/.678


def inspect(case, summary):
    rows = {int(i): r for i, r in case["selected"].items()}
    unit = case["unit"]
    cells = []
    for i, (mass, cold, _, _, volume) in rows.items():
        density = mass/volume
        data = {}
        for rule in RULES:
            key = "synthetic-"+rule
            join = case["thresholds"][key]
            result = case["results"][key]
            threshold = join["density"]
            history = result["levels"]["8"]["rows"][str(i)]
            initial = cold*sqrt(density/threshold)/2100 if density > threshold else 0.
            data[rule] = dict(density_over_threshold=density/threshold,
                              phase=result["phases"][str(i)],
                              initial_rate_msun_yr=initial/unit*UNIT,
                              gross_million_msun=history[0]/unit*UNIT)
        cells.append(dict(index=i, nH=.76e-6*density/1.67262192595e-27,
                          cold_mass_million_msun=cold/unit*UNIT, response=data))
    for rule in RULES:
        total = fsum(c["response"][rule]["gross_million_msun"] for c in cells)
        need(isclose(total, summary["synthetic-"+rule]["gross"]*UNIT, rel_tol=1e-12),
             "formed mass")
    losses = {}
    for c in cells:
        r = c["response"]
        kind = "retained" if r["atomic"]["phase"] != "Exit" else "exiting"
        losses.setdefault(kind, []).append(r["fixed"]["gross_million_msun"] -
                                           r["atomic"]["gross_million_msun"])
    losses = {k: fsum(v) for k, v in losses.items()}
    difference = fsum(losses.values())
    return dict(cells=sorted(cells, key=lambda c: -c["nH"]), loss_million_msun=losses,
                fraction_from_exits=losses.get("exiting", 0)/difference if difference else None)


if __name__ == "__main__":
    summary = json.loads(Path("summary.json").read_bytes())
    need(summary["passed"], "prior comparison")
    result = {}
    for name in KEYS:
        filename = name+".json"
        need(digest(filename) == summary["inputs"][filename], "prior case")
        case = json.loads(Path(filename).read_bytes())
        result[name] = inspect(case, summary["cases"][name])
    need(result["resume"] == result["public"], "restart")
    report = dict(cases=result, inputs={k: digest(k) for k in
                  ["summary.json", "reduce.py", "attribution.py"]})
    data = (json.dumps(report, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(data)
    print("Verified", sha256(data).hexdigest())
