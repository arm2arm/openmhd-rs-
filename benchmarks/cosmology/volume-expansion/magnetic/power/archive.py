"""Read the parent reduced archive; the original full stdout is not in this checkout."""
import hashlib
import json
from math import fsum
from pathlib import Path


def partition(case, receipt):
    assert case["output_sha256"] == receipt["output_sha256"]
    assert case["workflow"] == receipt["name"]
    forces = case["forces"]
    terms = {}
    for key in ["pm_energy", "diagonal", "short_gas", "short_cross", "short_points"]:
        terms[key] = fsum(
            (step["sources"][0]["a"] + step["sources"][1]["b"]) / 2
            * (forces[i+1][key] - forces[i][key])
            for i, step in enumerate(case["steps"])
        ) * (-1 if key == "diagonal" else 1)
    for key in ["gas_work", "dm_work"]:
        terms[key] = fsum(step[key] for step in case["steps"])
    defect = fsum(terms.values())
    assert abs(defect - case["replay_defect"]) < 1e-14
    return dict(terms, defect=defect)


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1]
    archive = (path / "through-d.json").read_bytes()
    receipts = json.loads((path / "rows/provenance.json").read_bytes())["runs"]
    print("through-d.json", hashlib.sha256(archive).hexdigest())
    for count in (2, 4):
        keys = [f"expanding-offset-{field}-{count}" for field in ("guide", "zero")]
        for key in keys:
            print(receipts[key]["name"])
        g, z = [partition(json.loads(archive)["cases"][key], receipts[key]) for key in keys]
        print("term guide zero guide-minus-zero")
        for key in g:
            print(key, *(f"{v:+.10e}" for v in (g[key], z[key], g[key]-z[key])))
        print(f"relative reduction {1 - g['defect']/z['defect']:.6%}")
