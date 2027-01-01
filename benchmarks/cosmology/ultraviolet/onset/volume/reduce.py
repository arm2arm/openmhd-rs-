"""Summarize fixed-volume response from the five verified REANA reports."""
from collections import Counter
from hashlib import sha256
import json
from math import fsum, isclose
from pathlib import Path

KEYS = ("zero", "public", "fine", "resume", "low-direct")
RULES = ("fixed", "ionized", "atomic")


def need(ok, what):
    if not ok:
        raise ValueError(what)


def digest(name):
    return sha256(Path(name).read_bytes()).hexdigest()


def check_case(doc, name, meta):
    p = doc["parent"]
    need(p["key"] == name and p["a"] == .205 and
         (p["radiation"] is None) == (name == "zero"), "selected history")
    need(doc["inputs"] == meta["inputs"] and meta["workflow"]["status"] == "finished"
         and meta["report"] == digest(name+".json"), "receipt")
    cells = {int(i): row for i, row in doc["selected"].items()}
    unit = doc["unit"]
    table = {}
    for key, entry in doc["thresholds"].items():
        measurement = doc["results"][key]
        ids = sorted(i for i, cell in cells.items() if cell[0] > cell[4]*entry["density"])
        need(ids == measurement["above"], "density classification")
        if key.endswith("-fixed"):
            need(len(ids) == p["dense_cells"] and
                 isclose(measurement["above_mass"], p["dense_mass"], rel_tol=1e-12),
                 "known threshold")
        levels = measurement["levels"]
        for level in ("1", "4", "8"):
            raw = levels[level]
            need(set(raw["rows"]) == set(doc["selected"]), "cell IDs")
            for column, field in [(0, "formed"), (1, "locked"), (9, "cold"), (8, "gas")]:
                total = fsum(row[column] for row in raw["rows"].values())/unit
                need(total == raw[field], "inventory")
            need(set(raw["forming"]) <= set(ids), "subthreshold formation")
        final = levels["8"]
        table[key] = dict(dense=len(ids), eligible_mass=measurement["above_mass"],
                          opening_phases=dict(Counter(measurement["phases"].values())),
                          forming=len(final["forming"]), cold=final["cold"],
                          gross=final["formed"], locked=final["locked"], gas=final["gas"],
                          wind_J=final["wind_J"], four_to_eight=measurement["refinement"],
                          worst=max(r["worst"] for r in levels.values()),
                          passed=measurement["passed"])
    need(set(table) == {m+"-"+r for m in ("zero", "synthetic") for r in RULES},
         "treatments")
    need(doc["passed"] == all(t["passed"] for t in table.values()), "verdict")
    return table


def contrast(table, new, old):
    a, b = table[new], table[old]
    return dict(dense_difference=a["dense"]-b["dense"],
                gross_difference=a["gross"]-b["gross"],
                gross_relative=a["gross"]/b["gross"]-1 if b["gross"] else None)


def main():
    records = json.loads(Path("receipts.json").read_bytes())
    reports = {key: json.loads(Path(key+".json").read_bytes()) for key in KEYS}
    joins = reports["public"]["thresholds"]
    reference = reports["public"]["inputs"]
    tables, effects = {}, {}
    failed = []
    for key, doc in reports.items():
        need(doc["thresholds"] == joins and all(h == reference[k] for k, h in
             doc["inputs"].items() if k != "parent.json"), "shared thresholds and physics")
        table = tables[key] = check_case(doc, key, records["cases"][key])
        effects[key] = {m: contrast(table, m+"-atomic", m+"-fixed")
                        for m in ("zero", "synthetic")}
        effects[key].update({r: contrast(table, "synthetic-"+r, "zero-"+r) for r in RULES})
        failed.extend([key+"/"+k for k, v in table.items() if not v["passed"]])
    original, resumed = reports["public"], reports["resume"]
    same = (original["parent"]["rows"] == resumed["parent"]["rows"] and
            all(original[k] == resumed[k] for k in ("unit", "selected", "results")))
    if not same:
        failed.append("restart")
    hashes = {k: digest(k) for k in ["receipts.json", "reduce.py"]+[n+".json" for n in KEYS]}
    return dict(inputs=hashes, passed=not failed, failed=failed, same=same,
                thresholds=joins, cases=tables, contrasts=effects)


if __name__ == "__main__":
    path = Path("result.json")
    path.write_text(json.dumps(main(), sort_keys=True, indent=2, allow_nan=False)+"\n")
    print("Verified", digest(path))
