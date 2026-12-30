"""Strict raw history verdict and separate wall-clock column diagnostic."""
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import sys


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def history(label, outputs):
    path = Path(label+".tsv")
    require(digest(path) == outputs["history.tsv"], label+" history")
    data = path.read_bytes()
    lines = data.splitlines(keepends=True)
    require(len(lines) == 4, "initial history and three stops")
    physical, timers = [], []
    for i, line in enumerate(lines):
        require(line.endswith(b"\n"), "unterminated history row")
        fields = line[:-1].split(b"\t")
        require(len(fields) == 13 and int(fields[1]) == i
                and all(isfinite(float(v)) for v in fields) and float(fields[12]) >= 0,
                label+" box history columns")
        physical.append(b"\t".join(fields[:12])+b"\n")
        timers.append(fields[12].decode("ascii"))
    return dict(non_timing_sha256=sha256(b"".join(physical)).hexdigest(), seconds=timers)


def main(source, reader):
    require(digest("controls.json") == source and digest(__file__) == reader, "inputs")
    raw = json.loads(Path("controls.json").read_bytes())
    controls = raw["controls"]
    require(len(controls) == 20 and len({c["run"]["name"] for c in controls.values()}) == 20,
            "independent cases")
    results = dict(controls=source, source=reader, tables={}, comparisons={})
    for label, record in controls.items():
        plan = record["plan"]
        build = raw["builds"]["mpi" if plan["ranks"] > 1 else "root"]
        require(label == plan["label"] and plan["build"] == build["plan"]
                and plan["binary"] == build["solver"] and record["passed"]
                and record["run"]["status"] == "finished", label)
        if "outputs" in record:
            results["tables"][label] = history(label, record["outputs"])
        else:
            failed = record["commands"][-1]
            require(failed["status"] != 0 and failed["rejection"], label+" negative test")
    require(len(results["tables"]) == 7, "positive cases")
    for mode in ("serial", "mpi"):
        keys = [mode+"-"+variant for variant in ("legacy", "full", "resume")]
        outputs = [controls[k]["outputs"] for k in keys]
        require(all(o.keys() == outputs[0].keys() for o in outputs), "output set")
        raw_tests = {k: len({o[k] for o in outputs}) == 1 for k in outputs[0]}
        history_test = len({results["tables"][k]["non_timing_sha256"] for k in keys}) == 1
        exact = all(raw_tests.values())
        non_timing = history_test and all(v for k, v in raw_tests.items() if k != "history.tsv")
        results["comparisons"][mode] = dict(raw_bytes=raw_tests, strict_pass=exact,
                                            without_elapsed_seconds=non_timing)
    results["strict_pass"] = all(v["strict_pass"] for v in results["comparisons"].values())
    path = Path("comparison.json")
    path.write_text(json.dumps(results, indent=2, sort_keys=True)+"\n")
    print("Registered raw gate", results["strict_pass"], "Verified", digest(path))


if __name__ == "__main__":
    main(*sys.argv[1:])
