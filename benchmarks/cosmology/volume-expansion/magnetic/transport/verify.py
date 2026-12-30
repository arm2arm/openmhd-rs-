"""Verify workflow identity and common binary before replaying the histories."""
import json
import re
from hashlib import sha256
from historical import numerical_digest
from measure import authenticate, HERE, v, require

SOURCES = ("review.py", "assignment.py", "shape.py")


def check_controls(table, count, filename, suite):
    jobs = json.loads((HERE/table).read_bytes())
    require(len(jobs) == count, "reader inventory")
    for key, row in jobs.items():
        require(row["cpu"] == row["threads"] == 1 and row["memory"] == "1Gi",
                "reader resource limits")
        require(row["args"] == ["python3", "-B", filename, suite+"."+key, "-v"], "reader command")
        require("Ran 1 test" in row["progress"] and row["progress"].strip().endswith("OK"),
                "one passing reader control")
        source = row["inputs"]
        receipt = row["receipt"].splitlines()
        for name, digest in source.items():
            parent = (HERE.parent.parent if name in SOURCES else
                      HERE.parent if name == "magnetic.py" else HERE)
            require((parent/name).is_file() and sha256((parent/name).read_bytes()).hexdigest() == digest
                    and digest+"  "+name in receipt, "reader source "+name)
        require(sha256(row["progress"].encode()).hexdigest() == row["output_sha256"]
                and receipt[-1] == row["output_sha256"]+"  progress"
                and receipt[-2] == "status 0", "reader receipt")
    return list(jobs.values())


def verify():
    controls = json.loads((HERE/"controls.json").read_bytes())
    jobs = [r for g in controls["controls"].values() for r in g.values()]
    jobs.extend(check_controls("reader.json", 4, "test_measure.py", "Work"))
    jobs.extend(check_controls("point-controls.json", 2, "test_points.py", "Points"))
    jobs.extend(check_controls("source-controls.json", 2, "test_sources.py", "Sources"))
    require(len(jobs) == 37, "control count")
    old = json.loads((HERE/"historical.json").read_bytes())
    parent = json.loads((HERE.parent/"through-d.json").read_bytes())
    require(set(old) == set(parent["cases"]), "archived inventory")
    for key, record in old.items():
        require(record["output_sha256"] == parent["cases"][key]["output_sha256"],
                "parent output hash")
    for stage in ("reference", "compare"):
        jobs.extend(json.loads((HERE/"rows"/(stage+".json")).read_bytes()).values())
        for case, raw in authenticate(stage):
            if case[1] == "offset" and not case[-1]:
                archive = old[v.name(case[:4])]
                require(archive["numerical_sha256"] == numerical_digest(raw) and
                        archive["fresh_sha256"] == sha256(raw).hexdigest(),
                        "historical physical output")
    require(len(jobs) == len({j["name"] for j in jobs}) == 57, "independent workflows")
    prefix = "om26-c2mw"+controls["source"][:8]
    require(all(re.fullmatch(prefix+r"[a-z0-9-]+\.1", j["name"]) for j in jobs),
            "registered job names")
    print("Verified 37 controls and 20 histories in 57 independent workflows.")


if __name__ == "__main__":
    verify()
