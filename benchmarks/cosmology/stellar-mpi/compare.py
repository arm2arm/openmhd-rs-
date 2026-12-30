"""Compare verified progress files named for the six registered cases."""
import json
from pathlib import Path
import sys


LIMIT = 1e-11
TABLES = ["gas", "dark", "stars", "births", "force"]
BUDGET = [
    "seconds", "expected", "formed", "returned", "drawn", "new_metals",
    "stellar_metals", "cooled", "heated", "supernovae", "stellar_thermal",
    "stellar_kinetic", "scaled_thermal", "scaled_binding", "scaled_wind", "sfr",
    "stellar_px", "stellar_py", "stellar_pz",
]
CASES = ["plain", "serial", "divided1", "divided2", "divided4", "guard4"]


def read(folder, name):
    lines = (folder / f"{name}.txt").read_text().splitlines()
    mode = name.rstrip("124")
    ranks = name[len(mode):] or "1"
    if lines[-1] != f"verified {mode} {ranks}":
        raise ValueError(f"{name} missing completion")
    rows = [json.loads(line[4:]) for line in lines if line.startswith("BOX ")]
    steps = 2 if name in ("plain", "guard4") else 4
    if [r["step"] for r in rows] != list(range(steps)):
        raise ValueError(f"{name} missing endpoint")
    for row in rows:
        row["budget"] = dict(zip(BUDGET, row["budget"], strict=True))
    return rows


def compare(folder):
    cases = {name: read(folder, name) for name in CASES}
    serial = cases["serial"]
    plain = cases.pop("plain")[1]
    failures = []
    results = {}
    for case, rows in cases.items():
        worst = {}
        results[case] = worst

        def check(group, field, got, wanted, scale=None):
            if scale is None:
                scale = abs(wanted)
            error = abs(got - wanted)
            if not (error <= LIMIT * scale):
                failures.append((case, k, field, got, wanted, scale))
            relative = error / scale if scale else (0 if error == 0 else None)
            if relative is not None:
                worst[group] = max(worst.get(group, 0), relative)

        initial = rows[0]["inventory"]
        enrichment = 0.0
        for k, row in enumerate(rows):
            ref = serial[k]
            if (row["a"], row["stars"]) != (ref["a"], ref["stars"]):
                failures.append((case, k, "epoch or count"))
            for table, got, wanted in zip(TABLES, row["hash"], ref["hash"], strict=True):
                if got != wanted:
                    failures.append((case, k, table, got, wanted))
            budget = row["budget"]
            for field, wanted in ref["budget"].items():
                scale = None
                if field == "scaled_binding" and k > 0:
                    after = ref["a"] * ref["energy"][3]
                    scale = max(abs(after), abs(after - wanted))
                check("budget", field, budget[field], wanted, scale)
            for i, wanted in enumerate(ref["energy"]):
                check("energy", f"energy[{i}]", row["energy"][i], wanted)
            gas, metals, stars, in_stars = row["inventory"]
            enrichment += budget["new_metals"]
            check("mass", "mass", gas + stars, initial[0])
            check("metals", "metals", metals + in_stars, initial[1] + enrichment)
            if k == 1:
                check("mass", "mass vs plain", gas + stars, plain["inventory"][0])
                for i, wanted in enumerate(plain["momentum"]):
                    check("momentum", f"p[{i}]", row["momentum"][i], wanted)
                check("thermal", "thermal", row["energy"][0],
                      plain["energy"][0] + budget["scaled_thermal"], abs(plain["energy"][0]))
                check("kinetic", "kinetic", row["energy"][1], plain["energy"][1])
    return {"failures": failures, "maximum_relative": results,
            "count": [r["stars"] for r in serial[1:]],
            "sfr": [r["budget"]["sfr"] for r in serial[1:]]}


if __name__ == "__main__":
    result = compare(Path(sys.argv[1]))
    print(json.dumps(result, indent=2, allow_nan=False))
    sys.exit(bool(result["failures"]))
