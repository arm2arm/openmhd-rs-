"""Recompute the live K08 checks from the archived REANA progress files."""
from hashlib import sha256
import json
from pathlib import Path
import sys


LIMIT = 1e-11
TABLES = ["gas", "dark", "stars", "births", "force"]
G3 = [
    "seconds", "expected", "formed", "returned", "drawn", "new_metals",
    "stellar_metals", "cooled", "heated", "supernovae", "stellar_thermal",
    "stellar_kinetic", "scaled_thermal", "scaled_binding", "scaled_wind", "sfr",
    "stellar_px", "stellar_py", "stellar_pz",
]
LIVE = ["serial", "divided1", "divided2", "divided4", "guard4"]
CASES = ["plain", "stars", *LIVE]


def load(folder):
    receipts = json.loads((folder / "receipts.json").read_text())
    wrapper = sha256(Path(__file__).with_name("case.py").read_bytes()).hexdigest()
    if len(receipts) != len(CASES) or len({r["inputs"]["solver"] for r in receipts}) != 1:
        raise ValueError("incomplete case list or mixed executables")
    result = {}
    for rec in receipts:
        case = rec["case"]
        if case not in CASES or case in result:
            raise ValueError(f"unknown or duplicate case {case}")
        data = (folder / f"{case}.txt").read_bytes()
        if sha256(data).hexdigest() != rec["output_sha256"] or rec["inputs"]["case.py"] != wrapper:
            raise ValueError(f"changed output or wrapper for {case}")
        mode = case.rstrip("124")
        ranks = case[len(mode):] or "1"
        lines = data.decode().splitlines()
        if lines[-1] != f"verified {mode} {ranks}":
            raise ValueError(f"incomplete workflow for {case}")
        rows = [json.loads(line[4:]) for line in lines if line.startswith("BOX ")]
        holes = [json.loads(line[5:]) for line in lines if line.startswith("HOLE ")]
        if [r["step"] for r in rows] != list(range(2 if case == "plain" else 4)):
            raise ValueError(f"missing endpoint in {case}")
        if [h["step"] for h in holes] != ([1, 2, 3] if case in LIVE else []):
            raise ValueError(f"missing or unexpected seed in {case}")
        for h in holes:
            rows[h["step"]]["hole"] = h
        for row in rows:
            row["budget"] = dict(zip(G3, row["budget"], strict=True))
        result[case] = rows
    return result


def compare(runs):
    plain, stars, serial = (runs[key][1] for key in ("plain", "stars", "serial"))
    failures = []
    if runs["divided4"] != runs["guard4"]:
        failures.append(("guard4", "repaired run changed an endpoint"))
    results = {}
    for case in LIVE:
        worst = {}
        results[case] = worst

        def check(group, field, got, wanted, scale=None):
            if scale is None:
                scale = abs(wanted)
            error = abs(got - wanted)
            if not (error <= LIMIT * scale):
                failures.append((case, k, field, got, wanted, scale))
            if scale:
                worst[group] = max(worst.get(group, 0), error / scale)

        initial = runs[case][0]["inventory"]
        enrichment = 0.0
        for k, row in enumerate(runs[case]):
            ref = runs["serial"][k]
            if (row["a"], row["stars"]) != (ref["a"], ref["stars"]):
                failures.append((case, k, "epoch or count"))
            for table, got, wanted in zip(TABLES, row["hash"], ref["hash"], strict=True):
                if got != wanted:
                    failures.append((case, k, table, got, wanted))
            for key in ["energy", "inventory", "momentum"]:
                for i, (got, wanted) in enumerate(zip(row[key], ref[key], strict=True)):
                    check(key, f"{key}[{i}]", got, wanted)
            if not k:
                continue
            hole, expected = row["hole"], ref["hole"]
            if hole["hash"] != expected["hash"] or hole["state"] != expected["state"]:
                failures.append((case, k, "black hole state"))
            for key in ["sample", "last", "total"]:
                for i, (got, wanted) in enumerate(zip(hole[key], expected[key], strict=True)):
                    check("hole", f"{key}[{i}]", got, wanted)
            after = ref["a"] * ref["energy"][3]
            binding = max(abs(after), abs(after - ref["budget"]["scaled_binding"]))
            budget = row["budget"]
            for field, wanted in ref["budget"].items():
                scale = binding if field == "scaled_binding" else None
                check("budget", field, budget[field], wanted, scale)
            mass, metal, active = hole["state"][:3]
            if not (mass > 0 and metal > 0 and active == 0 and hole["sample"][0] < 1.2
                    and hole["total"][1:3] == [0, 0]):
                failures.append((case, k, "unexpected seed or activation"))
            check("hole", "seed inventory", mass, hole["total"][0])
            gas, metals, in_stars, stellar_metals = row["inventory"]
            enrichment += budget["new_metals"]
            check("mass", "mass", gas + in_stars + mass, initial[0])
            check("metals", "metals", metals + stellar_metals + metal, initial[1] + enrichment)
            if k == 1:
                if row["hash"][2:4] != stars["hash"][2:4]:
                    failures.append((case, k, "birth catalogue changed on seeding"))
                check("seed_debit", "gas vs seed", gas + mass, stars["inventory"][0])
                check("seed_debit", "metals vs seed", metals + metal, stars["inventory"][1])
                for i, wanted in enumerate(plain["momentum"]):
                    check("momentum", f"unsourced p[{i}]", row["momentum"][i], wanted)
                initial_energy = sum(plain["energy"][:3])
                change = budget["scaled_thermal"] + hole["last"][4]
                check("transfer", "thermal + kinetic + owed", sum(row["energy"][:3]),
                      initial_energy + change, abs(initial_energy))
                check("binding", "released", row["energy"][4],
                      plain["energy"][4] + budget["scaled_binding"], binding)

    return {
        "failures": failures,
        "max_relative": results,
        "seed_mass": serial["hole"]["state"][0],
        "seed_metals": serial["hole"]["state"][1],
        "gas_debit": stars["inventory"][0] - serial["inventory"][0],
        "metals_debit": stars["inventory"][1] - serial["inventory"][1],
        "stars": [r["stars"] for r in runs["serial"][1:]],
        "host_mass": [r["hole"]["sample"][0] for r in runs["serial"][1:]],
    }


if __name__ == "__main__":
    result = compare(load(Path(sys.argv[1])))
    print(json.dumps(result, indent=2, allow_nan=False))
    sys.exit(bool(result["failures"]))
