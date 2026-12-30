"""Verify archived outputs, then compare the registered divided G3 cases."""
from hashlib import sha256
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


def verified(folder, names, regression_count):
    receipts = json.loads((folder / "receipts.json").read_text())
    wrapper = sha256(Path(__file__).with_name("case.py").read_bytes()).hexdigest()
    outputs = set()
    binaries = set()
    tests = set()
    for rec in receipts:
        if "output" in rec:
            output = rec["output"]
            outputs.add(output)
            binaries.add(rec["inputs"]["solver"])
            if output not in {f"{case}.txt" for case in names} or rec["inputs"]["case.py"] != wrapper:
                raise ValueError(f"{rec['name']} wrong output or case wrapper")
            raw = (folder / output).read_bytes()
        else:
            raw = rec["progress"].encode()
            if "test result: ok. 1 passed" not in rec["progress"]:
                raise ValueError(f"{rec['name']} incomplete test")
            tests.add(rec["args"][rec["args"].index("--exact") + 1])
        if sha256(raw).hexdigest() != rec["output_sha256"]:
            raise ValueError(f"{rec['name']} changed progress file")
    if len(receipts) != len(names) + regression_count or len(tests) != regression_count:
        raise ValueError("unexpected test count")
    if len(outputs) != len(names) or len(binaries) != 1:
        raise ValueError("incomplete replay or inconsistent executable")
    return {name: read(folder, name) for name in names}


def compare(cases, reference="serial", control=None):
    serial = cases[reference]
    plain = control[1] if control else None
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
            if plain and k == 1:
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
    folder = Path(sys.argv[1])
    first = verified(folder, CASES, 11)
    replay = verified(folder / "rerun", CASES + ["empty4", "emptyref"], 0)
    for name in first:
        if first[name] != replay[name]:
            raise ValueError(f"{name} changed in the repeat run")
    controls = {name: replay[name] for name in ("empty4", "emptyref")}
    result = {
        "dense": compare({k: first[k] for k in CASES if k != "plain"}, control=first["plain"]),
        "empty_owners": compare(controls, reference="emptyref"),
    }
    print(json.dumps(result, indent=2, allow_nan=False))
    sys.exit(any(r["failures"] for r in result.values()))
