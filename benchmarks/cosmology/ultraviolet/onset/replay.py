"""Replay the pressure reduction and verify all six gap inventories on Linux."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
DATA = HERE / "evidence"
GAPS = HERE / "gaps"


def require(condition, label):
    if not condition:
        raise ValueError(label)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def canonical(data):
    raw = json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n"
    return sha256(raw.encode()).hexdigest()


def reduction(workflows):
    receipts = read(DATA / "receipts.json")
    records = read(DATA / "records.json")["records"]
    require(len(records) == 28 and set(records) == set(receipts["cases"]), "case coverage")
    for key, record in records.items():
        result = record["result"]
        plan = result["plan"]
        require(canonical(result) == record["sha256"] == receipts["cases"][key]["result"], key)
        require(canonical(plan) == result["plan_sha256"], key+" plan")
        require(record["run"]["name"] == "om26-onset-"+result["plan_sha256"][:10]+"-"+key,
                key+" run")
        require(digest(HERE / "worker.py") == plan["inputs"]["worker.py"], "worker")
    receipt = workflows["summary"]
    token = receipts["plan"]
    require(receipt["run"]["status"] == "finished" and
            receipt["run"]["name"] == "om26-onset-"+token[:10]+"-summary", "summary run")
    require(set(receipt["outputs"]) == {"overview.json", "comparison.csv", "receipts.json"},
            "summary coverage")
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        for file in (HERE/"summary.py", DATA/"plan.json", DATA/"records.json"):
            shutil.copyfile(file, tmp / file.name)
        subprocess.run([sys.executable, "-B", "summary.py", token], cwd=tmp, check=True)
        for name, tag in receipt["outputs"].items():
            require(digest(tmp / name) == digest(DATA / name) == tag, "changed "+name)
    return read(DATA / "overview.json")


def gaps(workflows, summary):
    names = {"synthetic-"+s for s in ("q4", "q5", "q6", "q7", "a200", "a205")}
    require(set(summary["failures"]) == set(workflows["gaps"]) == names, "failed comparisons")
    total = 0
    files = [HERE/"compare.py", HERE.parent/"reference/reference.py",
             GAPS/"audit.py", GAPS/"PROTOCOL.md"]
    inputs = {path.name: digest(path) for path in files}
    for key, receipt in workflows["gaps"].items():
        folder = GAPS / key
        for field, name in (("plan", "plan"), ("result", "result"), ("raw", "unavailable")):
            require(digest(folder / (name+".json")) == receipt[field], key+" "+name)
        plan = read(folder/"plan.json")
        result = read(folder/"result.json")
        rows = read(folder/"unavailable.json")
        require(plan["files"] == inputs and plan["original"] == digest(DATA/"overview.json"),
                key+" inputs")
        targets = summary["evidence"][key]["targets"]
        require(plan["inventory"] == targets["thermal"] and "thermal" not in
                summary["evidence"][key]["joins"], key+" thermal decision")
        run = receipt["run"]
        require(run["name"] == "om26-gaps-"+receipt["plan"][:10]+"-"+key and
                run["status"] == "finished", key+" workflow")
        require(result["plan"] == receipt["plan"] and result["log"] == receipt["raw"]
                and result["case"] == plan["case"], key+" original report")
        n = len(rows)
        require(n == result["gaps"] == result["expected_gaps"] == plan["inventory"]["gaps"]
                == result["positive_throughout"] == result["cmb_sign_reversals"],
                key+" counts")
        require(result["agrees"] and result["consecutive_low"] and result["last_gap"] == rows[-1]
                and result["first_valid"]["i"] == n and result["density_relative_error"] <= 1e-8,
                key+" crossings")
        for i, row in enumerate(rows):
            require(row["i"] == i and row["atomic"] < row["photo"] and row["min_loss"] > 0
                    and row["cold_loss"] == row["atomic"]-row["photo"]+row["cmb"] > 0
                    and row["hot_loss"] > 0, key+" signed loss")
        total += n
    require(total == 854, "failed density nodes")
    return total


if __name__ == "__main__":
    require(sys.platform == "linux" and __debug__, "use unoptimized Linux Python")
    records = read(DATA / "workflows.json")
    overview = reduction(records)
    nodes = gaps(records, overview)
    print("VERIFIED", overview["comparisons"], "comparisons,", nodes, "gap nodes,",
          len(overview["failures"]), "thermal failures retained")
