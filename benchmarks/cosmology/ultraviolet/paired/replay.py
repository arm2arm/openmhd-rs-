"""Verify the paired UV observations and portable timing records on a worker."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
DATA = HERE/"evidence/both"
TIME = HERE/"evidence/timing-64"


def require(ok, name):
    if not ok:
        raise ValueError(name)


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def provenance(cases):
    attempts = read(DATA/"attempts.json")
    limits = read(DATA/"timeouts.json")
    require(set(attempts) == set(cases) - {"mpi"}, "trajectory list")
    require(len(limits) == 8 and set(limits) == {k for k,v in attempts.items() if "first" in v},
            "timeout list")
    for name, run in attempts.items():
        state = cases[name]
        plan = state["plan_sha256"]
        require(state["run"] == run["completed"] and state["run"]["status"] == "finished"
                and plan == run["execution"]["case_sha256"], "case identity "+name)
        if name in limits:
            limit = limits[name]
            first = run["first"]
            require(first["status"] == "failed" and first["name"] == state["run"]["name"]
                    and first["name"]+"."+str(first["run_number"]) == limit["workflow"]
                    and state["run"]["run_number"] == "1.1", "attempts "+name)
            require(run["original"]["case_sha256"] == plan
                    and run["original"]["timeout_s"] == 3600
                    and run["execution"]["timeout_s"] == 14400, "retry "+name)


def timing(cases):
    report = read(TIME/"timing.json")
    receipt = read(TIME/"receipt.json")
    jobs = read(TIME/"timing-input.json")
    require(digest(TIME/"timing.json") == receipt["timing"] and
            receipt["run"]["status"] == "finished", "timing receipt")
    require(digest(TIME/"timing-input.json") == report["plan"] and
            digest(TIME/"intervals.csv") == report["intervals"] and
            digest(HERE/"timing.py") == report["source"], "timing input")
    require(set(jobs) == set(report["profiles"]) and len(jobs) == 12, "timing coverage")
    with (TIME/"intervals.csv").open(newline="") as file:
        rows = list(csv.DictReader(file))
    require(len(rows) * 8 == report["process_reports"] == 3888, "timing row count")
    for name, job in jobs.items():
        case = cases[name]
        require(job["run"] == case["run"] and job["progress"] == case["progress"] and
                job["receipt"] == case["receipt_sha256"], name+" trace")
        intervals = [r for r in rows if r["case"] == name]
        require([float(r["a"]) for r in intervals] == job["epochs"] == case["plan"]["pair"]["epochs"]
                and [int(r["step"]) for r in intervals] == list(range(1,job["steps"]+1)),
                name+" clock")
        profile = report["profiles"][name]
        require(sum(int(r["driver_ns"]) for r in intervals)/1e9 == profile["driver_s"]
                and max(int(r["peak_bytes"]) for r in intervals) == profile["max_rank_peak_bytes"]
                and sum(int(r["sent_bytes"]) for r in intervals) == profile["logical_sent_bytes"],
                name+" costs")


def replay():
    receipt = read(DATA/"receipts.json")
    require(set(receipt["outputs"]) == {"cases.json", "summary.json", "pairs.csv",
                                       "evolution.csv", "paired.html"}, "output list")
    require(digest(HERE/"report.py") == receipt["renderer"] and
            all(receipt[key]["status"] == "finished" for key in ("analysis","report")), "reduction")
    cases = read(DATA/"cases.json")
    provenance(cases)
    timing(cases)
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        for file in (DATA/"cases.json", HERE/"compare.py", HERE/"report.py"):
            shutil.copyfile(file, tmp / file.name)
        shutil.copyfile(HERE.parent/"evidence/cases.json", tmp/"reference.json")
        for cmd, args in (("compare.py", ("cases.json","reference.json","compare.py")),
                          ("report.py", ("report.py","summary.json"))):
            subprocess.run([sys.executable, "-B", cmd, *(digest(tmp/p) for p in args)],
                           cwd=tmp, check=True)
        for name, tag in receipt["outputs"].items():
            require(tag == digest(DATA/name) == digest(tmp/name), name)
    require(read(DATA/"summary.json")["matched"], "continuous reference")
    print("VERIFIED 16 trajectories, 8 retries, 486 timed fine intervals and 5 archive files")


if __name__ == "__main__":
    replay()
