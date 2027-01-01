"""Independent REANA reduction. Stage ../compare.py as common.py."""
import json
from pathlib import Path
import sys

from common import N, check, digest, read, rows


def need(ok, what):
    if not ok:
        raise ValueError(what)


def expected():
    for label, seed in (("seed", 1e-14), ("zero", 0.)):
        yield label+"-reference", ("reference", 1, seed)
        for ranks in (1, 2, 3):
            yield f"{label}-{ranks}", ("direct", ranks, seed)
    for start, end in ((2, 3), (3, 2)):
        yield f"from-{start}-to-{end}", ("restart", end, 1e-14)
    for mode in ("coarse", "shared"):
        yield mode, (mode, 3, 1e-14)
    for mode in ("eta", "depth", "shared-clock", "forged", "damage"):
        yield "invalid-"+mode, (mode, 3, 1e-14)


def compare(plan):
    cases = plan["cases"]
    wanted = dict(expected())
    need(cases.keys() == wanted.keys(), "case inventory")
    records, data, guards = {}, {}, {}
    for name, evidence in cases.items():
        record = json.loads(read(name+".json", evidence["result"]))
        config = record["plan"]
        need(record["passed"] and config["source"] == plan["revision"] and
             config["binary"]["raw"] == plan["binary"], name+" input identity")
        need(config["case"] == name and record["plan_sha256"] == evidence["plan"] and
             digest((json.dumps(config, sort_keys=True, indent=2)+"\n").encode()) == evidence["plan"],
             name+" workflow plan")
        action, ranks, seed = wanted[name]
        need((config["action"], config["ranks"], config["seed"]) == wanted[name], name+" setup")
        calls = record["calls"]
        owners = ([5-ranks] if action == "restart" else [2] if name.startswith("invalid-") else [])
        need([c["ranks"] for c in calls] == owners+[ranks], name+" rank count")
        need(all(c["exit"] == 0 and len(c["profiles"]) == c["ranks"]
                 for c in (calls[:-1] if name.startswith("invalid-") else calls)), name+" calls")
        if name.startswith("invalid-"):
            need(record["rejected"] == action and record["unchanged"] and
                 calls[-1]["exit"] and calls[-1]["rejection"], name+" rejection")
            guards[action] = calls[-1]["rejection"]
            continue
        need(record["steps"] == 2 and record["linear"] == 0 and record["min_thermal"] > 0,
             name+" step, fit or thermal energy")
        need(action == "reference" or record["labels"] == N, name+" label count")
        clock = record["clock"]
        need(clock == [t for c in calls for t in c["clock"]], name+" combined clocks")
        if action == "shared":
            need(not clock, "shared clock")
        elif action == "coarse":
            need(len(clock) == 2 and all(t["bins"] == [N] and t["drifts"] == 1 for t in clock),
                 "coarse clock")
        else:
            need(len(clock) == 2 and all(c["flags"][-2:] == ["0.0001", "8"] for c in calls),
                 name+" settings")
            need(any(sum(n > 0 for n in t["bins"]) > 1 and sum(t["kicks"][1:]) > 0
                     and t["drifts"] > 1 for t in clock), name+" no split or fine kicks")
        data[name] = read(name+".bin", record["physical"])
        records[name] = record
    results = {}
    for name, actual in data.items():
        if name.endswith("reference") or name == "shared":
            continue
        ref = ("shared" if name == "coarse" else
               "zero-reference" if name.startswith("zero") else "seed-reference")
        pairs = rows(actual, data[ref])
        histories = [sum(records[k]["history"], []) for k in (name, ref)]
        pairs["history"] = check(*histories)
        same_clock = name == "coarse" or records[name]["clock"] == records[ref]["clock"]
        ok = same_clock and all(d["maximum"] <= 1e-11 for d in pairs.values())
        exact = actual == data[ref]
        result = dict(reference=ref, metrics=pairs, physical_bits=exact, schedule=same_clock)
        if name.startswith("from-"):
            direct = "seed-"+name[-1]
            result["restart_bits"] = (actual == data[direct] and all(
                records[name][k] == records[direct][k] for k in ("native", "field", "comoving")))
            ok = ok and result["restart_bits"]
        if name == "coarse":
            ok = ok and exact
        result["passed"] = ok
        results[name] = result
    need(len(results) == 9 and len(guards) == 5, "incomplete comparisons")
    return dict(revision=plan["revision"], binary=plan["binary"], comparisons=results,
                guards=guards, passed=all(v["passed"] for v in results.values()))


if __name__ == "__main__":
    manifest = json.loads(read("cases.json", sys.argv[1]))
    read("compare.py", sys.argv[2])
    read("common.py", sys.argv[3])
    report = compare(manifest)
    report.update(manifest=sys.argv[1], code=sys.argv[2], common=sys.argv[3])
    raw = (json.dumps(report, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("comparison.json").write_bytes(raw)
    print("RESULT", digest(raw), report["passed"])
    if not report["passed"]:
        sys.exit(1)
