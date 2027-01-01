"""Score both representations and keep the original failed comparisons."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from piece import TOL, check, save

ERRORS = ("density", "velocity", "heat", "pressure")


def read(name, digest=None):
    raw = Path(name+".json").read_bytes()
    check(digest is None or sha256(raw).hexdigest() == digest, "case digest")
    return json.loads(raw)


def jobs(name, tags, build):
    data = read(name)
    check(data["cpu"] == data["threads"] == 1 and data["memory"] == "2Gi", "worker")
    check(set(data["runs"]) == set(tags), "inventory")
    for tag, row in data["runs"].items():
        check("status 0\n" in row["receipt"], "successful command")
        check(sha256(row["progress"].encode()).hexdigest() == row["output_sha256"]
              and row["output_sha256"]+"  progress" in row["receipt"], "captured output")
        if name != "controls":
            check(build["programs"]["unit"]["raw"]+"  unit" in row["receipt"], "release executable")
        if name == "controls":
            check(row["progress"].startswith("PASS "+tag), "algebra")
        elif name == "methods":
            check(row["args"][2] in build["tests"] and row["args"][2] in row["progress"]
                  and "test result: ok. 1 passed; 0 failed" in row["progress"], "single Rust test")
        else:
            check(row["outputs"][tag+".json"]+"  summary.json" in row["receipt"]
                  and row["progress"].startswith("MATCH "+tag), "replay output")
    return data["runs"]


def percent(new, old):
    check(new >= 0 and old > 0, "positive comparison")
    return 100*(new/old-1)


def changes(work, key):
    return {k: percent(work[k][key], work[k]["native"]) for k in ("total", "crossing", "outside")}


def compare(row, count, index):
    check(row["index"] == index and row["samples"] == count and len(row["quarters"]) == 4,
          "complete crossing")
    work, profiles = row["work"], row["profile"]
    check(sum(work["status"].values()) == count, "front samples")
    reasons = []
    if work["total"]["accepted"] >= work["total"]["native"]:
        reasons.append("work")
    for mode in ("accepted", "accepted_pieces"):
        for key in ERRORS:
            if profiles[mode][key] > profiles["native"][key]+TOL:
                reasons.append(mode+" "+key)
    if not work["split"].get("0", 0):
        reasons.append("no true split")
    k, earlier = row["variance"], row["previous"]
    check(earlier["velocity"] > profiles["native"]["velocity"]+TOL
          and abs(earlier["variance"]["coupled"]-k["exact"]) >= abs(k["native"]-k["exact"]),
          "one-segment failures preserved")
    before = abs(k["native"]-k["exact"])
    comparisons = {}
    for key in ("raw", "accepted"):
        after = abs(k[key]-k["exact"])
        comparisons[key] = "closer" if after < before else "unchanged" if after == before else "worse"
        check(abs(k[key]-k[key+"_outer"]-k[key+"_inner"]) <= TOL, "mode decomposition")
    if comparisons["accepted"] != "closer":
        reasons.append("variance")
    variance = {key: value/k["exact"] for key, value in k.items() if key != "exact"}
    for mode in ("raw", "accepted"):
        variance[mode+"_change"] = (k[mode]-k["native"])/k["exact"]
        variance[mode+"_outer_change"] = (k[mode+"_outer"]-k["native"])/k["exact"]
    return dict(failures=reasons, raw_work=changes(work, "raw"), work=changes(work, "accepted"),
                requested=work["requested"], corrected=work["corrected"], split=work["split"],
                swept=work["swept"], quarters=[changes(q,"accepted") for q in row["quarters"]],
                profiles={mode: {key: percent(values[key], profiles["native"][key]) for key in ERRORS}
                          for mode, values in profiles.items() if mode != "native"},
                variance=variance, variance_outcome=comparisons)


def span(values):
    return [min(values), max(values)]


def inventory(rows):
    def ranges(parent):
        return {key: span([row[parent][key] for row in rows]) for key in rows[0][parent]}

    counts = Counter(k for row in rows for k in row["failures"])
    totals = {k: sum((Counter(row[k]) for row in rows), Counter())
              for k in ("requested", "corrected", "split", "swept")}
    quarters = [{k: span([row["quarters"][i][k] for row in rows])
                 for k in rows[0]["quarters"][0]} for i in range(4)]
    profiles = {mode: {k: span([row["profiles"][mode][k] for row in rows]) for k in ERRORS}
                for mode in rows[0]["profiles"]}
    # Describe the extra mode only for cases with a positive measured gain.
    parts = [row["variance"]["accepted_inner"]/row["variance"]["accepted_change"]
             for row in rows if row["variance"]["accepted_change"] > 0]
    return dict(inner_share=span(parts) if parts else None, gains=len(parts), failures=counts, passed=sum(not row["failures"] for row in rows), **totals,
                work=ranges("work"), raw_work=ranges("raw_work"),
                profiles=profiles, variance=ranges("variance"),
                variance_outcome={mode: Counter(row["variance_outcome"][mode] for row in rows)
                                  for mode in ("accepted", "raw")}, quarters=quarters)


def main():
    tags = [f"collision-{n}-{r}" for n in (64, 128, 256) for r in (16, 32)]
    build = read("build")
    check(build["status"] == "finished" and all(c["status"] == 0 for c in build["commands"]),
          "compiled and checked")
    jobs("controls", ("limiter",), build)
    jobs("methods", ("linear", "invalid", "response", "native", "translated", "reject",
                     "impulses", "boost"), build)
    verified = jobs("cases", tags, build)
    decisions, by_case, audits = {}, {}, []
    pairs, frames, repeat = 0, 0, 0.
    for tag in tags:
        _, size, cadence = tag.split("-")
        n, rate = int(size), int(cadence)
        raw = read(tag, verified[tag]["outputs"][tag+".json"])
        check(raw["tag"] == tag and set(raw["scores"]) == {"plus", "minus"}
              and raw["audit"]["pairs"] == 8*rate, "history identity")
        pairs += raw["audit"]["pairs"]
        frames += raw["audit"]["count"]
        repeat = max(repeat, raw["audit"]["coupled"])
        audits.append(raw["checks"])
        for side, records in raw["scores"].items():
            check(len(records) == 2, "both crossings")
            for idx, row in enumerate(records):
                decisions[tag+"-"+side+"-"+str(idx)] = compare(row, 4*rate, n//8+idx)
        group = [v for k, v in decisions.items() if k.startswith(tag+"-")]
        stat = inventory(group)
        by_case[tag] = stat
        print(tag, "work", stat["work"]["total"], "applied", stat["split"],
              "variance change", stat["variance"]["accepted_change"], "errors", stat["failures"])
    check(len(decisions) == 24 and repeat <= TOL, "previous reproduction")
    checks = {name: {k: function(r[name][k] for r in audits) for k in audits[0][name]}
              for name, function in (("minimum", min), ("maximum", max), ("errors", max))}
    counts = sum((Counter(r["statuses"]) for r in audits), Counter())
    check(sum(counts.values()) == pairs, "inventory")
    check(max(checks["errors"].values()) <= TOL and
          max(checks["errors"][k] for k in ("parent_work","child_work","requested")) <= 1e-14
          and min(checks["minimum"].values()) > 0 and checks["maximum"]["iterations"] <= 32
          and checks["maximum"]["delta"] <= 5e-13 and checks["maximum"]["reflection"] <= 1e-10,
          "fixed limits")
    stats = inventory(list(decisions.values()))
    check(dict(stats["requested"]) == {"0": 540, "-1": 4}, "frozen work requests")
    passed = stats["passed"] == len(decisions)
    audit = dict(pairs=pairs, frames=frames, repeat=repeat, checks=checks, statuses=counts,
                 solved=sum(r["solved"] for r in audits))
    print("qualified one-step comparison", passed, "audit", audit)
    for k, v in stats.items():
        print(k, v)
    save("summary.json", dict(qualified=passed, live=False, audit=audit, statistics=stats,
                              groups=by_case, comparisons=decisions))


if __name__ == "__main__":
    main()
