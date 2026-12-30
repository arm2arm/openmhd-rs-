"""Audit new prefixes against each other and the two archived clocks."""
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
BINARIES = {
    "conditional": "7fed3e9da69658b143211f55b7a676d59de83767231c3b0fac033071efa19ff3",
    "unconditional": "9c4b3557854ab098dce2739bd3a9dbb3b8ed05b0f1f97ae308402f7399218eba",
}
sys.path.insert(0, str(HERE.parent))
from sheet import read  # noqa: E402


def differences(a, b):
    """Report differences in all common columns, separately from coverage."""
    out = {}
    for x, y in zip(a, b):
        for k in sorted(x.keys() & y.keys() - {"seconds"}):
            if x[k] != y[k]:
                v = out.setdefault(k, dict(first=[x["t"], x[k], y[k]], count=0, maximum=0))
                v["count"] += 1
                v["maximum"] = max(v["maximum"], abs(x[k]-y[k]))
    return out


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def verify_stage(group, label, stage, parent, state, solver):
    raw = (HERE/"logs"/(label+".txt")).read_bytes()
    r, = json.loads((HERE/"logs"/(group+".json")).read_bytes())
    d, p = json.loads(raw), json.loads(parent)
    parts = {"solver": solver, "parent": sha(parent), "rows": sha(p["history"].encode()),
             "saved": state["sha256"], "sheet.py": sha((HERE.parent/"sheet.py").read_bytes()),
             **{k: sha((HERE/k).read_bytes()) for k in ("resume.py", "checkpoints.py")}}
    args = p["args"].copy()
    args[8] = "6"
    args[1] = "900" if stage == "check" else "22500"
    if stage == "check":
        args[7] = str(state["time"])
    if (r["inputs"] != parts or r["output_sha256"] != sha(raw)
            or r["cpu"] != 48 or r["threads"] != 48 or r["memory"] != "16Gi"
            or r["args"] != ["python3", "-B", "resume.py", stage] or d["rc"] != 0
            or d["args"] != args or d["binary"] != solver or d["before"] != state
            or d["parent"] != sha(parent) or d["input_history"] != parts["rows"]
            or not d["history"].startswith(p["history"])):
        raise ValueError(f"{label}: broken lineage")
    if stage == "check":
        if (d["after"] != state or d["history"] != p["history"] or not d["log"].startswith("COMPLETE ")):
            raise ValueError(f"{label}: restart preflight failed")
    elif (d["after"]["time"] <= state["time"] or d["after"]["steps"] <= state["steps"]
          or d["after"]["halved"] < state["halved"]):
        raise ValueError(f"{label}: invalid clock")
    return raw, dict(workflow=r["name"], visibility=d["visibility"], stage=stage, log=d["log"].strip(),
                     sha256=sha(raw), state=d["after"]["sha256"])


def capture(mode, gas, originals):
    key = mode + gas
    log = HERE/"logs"/(key+".txt")
    receipt, = json.loads((HERE/"logs"/f"gr1{mode[0]}{gas}.json").read_text())
    raw = log.read_bytes()
    data = json.loads(raw)
    gamma, end = ("2", "8.25") if gas == "2" else ("5/3", "8.5")
    if (hashlib.sha256(raw).hexdigest() != receipt["output_sha256"]
            or data["binary"] != receipt["inputs"]["solver"]
            or data["binary"] != BINARIES[mode] or receipt["cpu"] != 48 or receipt["threads"] != 48
            or receipt["memory"] != "16Gi" or receipt["args"] != ["python3", "-B", "prefix.py", gas]
            or hashlib.sha256((HERE/"prefix.py").read_bytes()).hexdigest() != receipt["inputs"]["prefix.py"]
            or data["args"] != ["timeout", "3600", "./solver", gamma, "20", "512", "1",
                                end, "0.9", "48", "run"]):
        raise ValueError(f"{key}: receipt mismatch")
    terminal = json.loads((HERE/"checkpoints.json").read_bytes())[key]
    workflow = receipt["name"]
    second, = [v for v in json.loads((HERE/"retrievals.json").read_bytes()) if v["workflow"] == workflow]
    if (terminal != second["second"] or second["original"] != sha(raw)
            or second["history"] != sha(data["history"].encode())):
        raise ValueError(f"{key}: independent retrieval mismatch")
    stages = [dict(workflow=workflow, stage="original", log=data["log"].strip(),
                   sha256=sha(raw), state=terminal["sha256"])]
    n = 0
    while not originals and data["log"].startswith("STOPPED "):
        n += 1
        prefix, suffix = f"extg{n}", mode[0]+gas
        _, pre = verify_stage(prefix+"p"+suffix, f"pre{n}{key}", "check", raw, terminal, BINARIES[mode])
        raw, cont = verify_stage(prefix+"r"+suffix, f"cont{n}{key}", "resume", raw, terminal, BINARIES[mode])
        stages.extend([pre, cont])
        workflow = cont["workflow"]
        data = json.loads(raw)
        terminal = data["after"]
    rows = read(data["history"].encode(), True)
    if rows[-1]["t"] > float(end):
        raise ValueError(f"{key}: exceeded registered end")
    complete = data["rc"] == 0 and rows[-1]["t"] == float(end) and data["log"].startswith("COMPLETE ")
    fields = ("steps", "halved", "next_step", "held")
    if (terminal["binary"] != data["binary"] or not rows[-1]["t"] <= terminal["time"] <= float(end)
            or tuple(terminal[k] for k in fields) != struct.unpack("<QQdQ", bytes.fromhex(terminal["trailer"]))
            or any(terminal[k] < rows[-1][k] for k in fields[:2])
            or (complete and clocks(rows)[-1] != (terminal["steps"], terminal["halved"]))):
        raise ValueError(f"{key}: terminal counters")
    return rows, workflow, complete, data["rc"], terminal, stages


def clocks(rows):
    return [(int(r["steps"]), int(r["halved"])) for r in rows]


def compare(gas, originals):
    target = 34 if gas == "2" else 35
    historical = {}
    for rev in ("533b933f", "1705bdae"):
        path = HERE.parent/"sheet"/rev/"runs"/f"{gas}-20-512-1"/"history.tsv.gz"
        historical[rev] = read(gzip.decompress(path.read_bytes()), rev == "1705bdae")[:target]
    new, results = {}, {}
    for mode, reference in [("conditional", "1705bdae"), ("unconditional", "533b933f")]:
        rows, workflow, complete, rc, terminal, stages = capture(mode, gas, originals)
        new[mode] = rows
        n = len(rows)
        results[mode] = dict(
            workflow=workflow, stages=stages, complete=complete, rc=rc, end=rows[-1]["t"], last=clocks(rows)[-1],
            terminal={key: terminal[key] for key in ("time", "steps", "halved")},
            observed_matches={rev: clocks(rows)[-1] == clocks(h)[n-1] for rev, h in historical.items()},
            final_matches={rev: clocks(rows)[-1] == clocks(h)[-1] if complete else None
                           for rev, h in historical.items()},
            observed_differences={rev: differences(h[n-1:n], rows[-1:]) for rev, h in historical.items()},
            clock_matches=clocks(rows) == clocks(historical[reference]),
            differences={rev: differences(h, rows) for rev, h in historical.items()})
    a, b = new["conditional"], new["unconditional"]
    prior = differences(a[:target-1], b[:target-1])
    sufficient = (all(r["complete"] and r["clock_matches"] for r in results.values())
                  and not prior and clocks(a)[-1] != clocks(b)[-1])
    n = min(len(a), len(b), target-1)
    return dict(builds=results, prior_disagreements=prior, common_prior_rows=n,
                common_prior_end=a[n-1]["t"], target_end=(target-1)/4,
                final_differences=differences(a[target-1:], b[target-1:]) if min(len(a), len(b)) == target else None,
                sufficient=sufficient)


if __name__ == "__main__":
    print(json.dumps({g: compare(g, "--originals" in sys.argv) for g in ("2", "53")},
                     indent=2, allow_nan=False, sort_keys=True))
