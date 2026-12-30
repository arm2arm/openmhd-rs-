"""Read the six REANA receipts and recheck both snapshots and refusal inventories."""
import json
from math import isfinite
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
RECORDS = HERE / "evidence"
PREVIOUS = HERE.parents[1] / "particle-blocks/driver"
sys.path.insert(0, str(PREVIOUS))
import stationary as trial
sys.path.insert(0, str(HERE.parents[1] / "source-driver-mpi"))
from audit import audit, require, sha, verify_receipt

SOURCE = "df74be321babbeb8136dd26b1db49856494a2af8"
SOLVER = "a5b73f169f3045105a1cad4b5500cc7f21fea3eedfe2f3f486df1e1f4812f60c"
UNIT = "064a6982f6359a7a7a6004c4545139321d3f48f8cca71316fce2a88ceadc5f85"


def value(log, label):
    values = [s[len(label)+1:] for s in log.splitlines() if s.startswith(label + " ")]
    require(len(values) == 1, label + " count")
    return json.loads(values[0])


def report():
    jobs = json.loads((RECORDS / "receipts.json").read_bytes())
    controls = {"zero": "stationary_and_moving_boxes", "invalid": "invalid_momentum_is_not_stationary"}
    require(set(jobs) == trial.CASES | controls.keys(), "control matrix")
    seed = (RECORDS / "seed1.xz").read_bytes()
    result = {}
    for key, job in sorted(jobs.items()):
        group = "u" if key in controls else ("s" if key == "seed1" else "r")
        name = f"om26-zf30{SOURCE[:9]}{group}-{key}.1"
        if key in controls:
            args = ["timeout", "420", "./solver", "--exact", controls[key], "--nocapture"]
            log = verify_receipt(job, SOURCE, name, args, 1, "3Gi")
            require(job["inputs"]["solver"] == UNIT and "1 passed; 0 failed" in log and
                    "test " + controls[key] + " ... ok" in log, key)
            continue
        n = int(key[-1])
        args = ["timeout", "420", "python3", "-B", "stationary.py", key]
        log = verify_receipt(job, SOURCE, name, args, n, "4Gi")
        require(job["inputs"]["solver"] == SOLVER, "solver")
        for path in [HERE / "stationary.py", PREVIOUS / "case.py"]:
            require(job["inputs"][path.name] == sha(path.read_bytes()), "launcher")
        require(value(log, "COMMAND") == trial.command(key) and log.endswith("verified " + key + "\n"),
                "driver invocation")
        initial = {}
        if key in trial.READERS:
            require(job["inputs"]["previous.xz"] == sha(seed) and "INPUT " + sha(seed) in log, "seed")
            initial = trial.prepare(key, seed)
        else:
            require("CATALOGUE 2097152 " in log, "catalogue")
        before, after = value(log, "BEFORE"), value(log, "AFTER")
        require(before == {k: sha(b) for k, b in initial.items()}, "initial inventory")
        if key in {"nan2", "inf2"}:
            require(before == after and value(log, "EXIT") != 0 and "nonfinite history field" in log,
                    "invalid history")
            result[key] = "refused unchanged"
            continue
        ids = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", log)
        require(value(log, "EXIT") == 0 and sorted(int(i) for i, _ in ids) == list(range(n)) and
                len({pid for _, pid in ids}) == n, "MPI process set")
        raw = (RECORDS / (key + ".xz")).read_bytes()
        require(f"OUTPUT {sha(raw)} {len(raw)}" in log, "output archive")
        data = trial.unpack(raw)
        require(all(sha(b) == after[k] for k, b in data.items()), "raw files")
        end = trial.command(key)[11]
        require(after["a-" + end + ".bin"] == after["restart.bin"] != before.get("restart.bin"), "endpoint")
        for k, v in initial.items():
            if k.endswith(".tsv"):
                require(data[k].startswith(v), "history prefix")
        lines = [list(map(float, s.split())) for s in data["history.tsv"].splitlines()]
        require([v[1] for v in lines] == list(range(n + 1)) and
                all(len(v) == 13 and all(map(isfinite, v)) for v in lines), "box history")
        require(lines[0][5] == lines[0][9] == 0., "stationary row")
        state, *_ = audit(data, n, 4096, 0.1, 0.015625, float(end))
        result[key] = dict(steps=state["steps"], stars=state["stars"], drift=[v[9] for v in lines],
                           baryon_error=state["baryon_error"])
    return result


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
