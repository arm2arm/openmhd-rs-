"""Audit the untouched reference and decide on native output, independent of predictor quality."""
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


def changes(work):
    return {k: percent(work[k]["coupled"], work[k]["native"])
            for k in ("total", "crossing", "outside")}


def compare(row, count, index):
    check(row["index"] == index and row["samples"] == count and len(row["quarters"]) == 4,
          "complete crossing")
    work, profiles = row["work"], row["profile"]
    check(sum(work["status"].values()) == count, "front samples")
    reasons = []
    if work["total"]["coupled"] >= work["total"]["native"]:
        reasons.append("work")
    for key in ERRORS:
        if profiles["coupled"][key] > profiles["native"][key]+TOL:
            reasons.append(key)
    if not work["corrected"].get("0", 0):
        reasons.append("no true changes")
    k, prediction = row["variance"], row["predictor"]
    check(prediction["projection_work"] > TOL and prediction["mixed_losses"] > 0, "prior failures")
    before = abs(k["native"]-k["exact"])
    after = abs(k["coupled"]-k["exact"])
    if after >= before:
        reasons.append("variance")
    return dict(failures=reasons, work=changes(work), requested=work["requested"],
                corrected=work["corrected"], quarters=[changes(q) for q in row["quarters"]],
                profiles={key: percent(profiles["coupled"][key], profiles["native"][key])
                          for key in ERRORS},
                variance=dict(native=k["native"]/k["exact"], coupled=k["coupled"]/k["exact"],
                              predictor=prediction["predicted"]/k["exact"],
                              change=(k["coupled"]-k["native"])/k["exact"]),
                variance_outcome="closer" if after < before else "unchanged" if after == before else "worse",
                predictor=prediction)


def span(values):
    return [min(values), max(values)]


def inventory(rows):
    def ranges(parent):
        return {key: span([row[parent][key] for row in rows]) for key in rows[0][parent]}

    counts = Counter(k for row in rows for k in row["failures"])
    totals = {k: sum((Counter(row[k]) for row in rows), Counter()) for k in ("requested", "corrected")}
    quarters = [{k: span([row["quarters"][i][k] for row in rows])
                 for k in rows[0]["quarters"][0]} for i in range(4)]
    return dict(failures=counts, passed=sum(not row["failures"] for row in rows), **totals,
                work=ranges("work"), profiles=ranges("profiles"), variance=ranges("variance"),
                variance_outcome=Counter(row["variance_outcome"] for row in rows),
                quarters=quarters,
                prior_mixed=sum(row["predictor"]["mixed_losses"] for row in rows),
                prior_transfer=span([row["predictor"]["projection_work"] for row in rows]))


def combine(cases):
    def extreme(name, which):
        return {k: which(c[name][k] for c in cases) for k in cases[0][name]}

    def modes(name):
        group = [c[name] for c in cases]
        return {key: {k: reducer(c[key][k] for c in group) for k in group[0][key]}
                for key, reducer in (("minimum", min), ("residual", max), ("peak", max))}

    statuses = {k: sum((Counter(c[k]) for c in cases), Counter()) for k in ("status", "trial_status")}
    return dict(**statuses, change=extreme("change", max), native=modes("native"), trial=modes("trial"))


def main():
    tags = [f"collision-{n}-{r}" for n in (64, 128, 256) for r in (16, 32)]
    build = read("build")
    check(build["status"] == "finished" and all(c["status"] == 0 for c in build["commands"]),
          "compiled and checked")
    jobs("controls", ("limiter",), build)
    jobs("methods", ("native", "translated", "reject", "impulses", "boost"), build)
    verified = jobs("cases", tags, build)
    decisions, by_case, audits = {}, {}, []
    pairs, frames, repeat, endpoint = 0, 0, 0., 0.
    for tag in tags:
        _, size, cadence = tag.split("-")
        n, rate = int(size), int(cadence)
        raw = read(tag, verified[tag]["outputs"][tag+".json"])
        check(raw["tag"] == tag and set(raw["scores"]) == {"plus", "minus"}
              and raw["audit"]["pairs"] == 8*rate, "history identity")
        pairs += raw["audit"]["pairs"]
        frames += raw["audit"]["count"]
        repeat = max(repeat, raw["audit"]["repeat"])
        endpoint = max(endpoint, raw["audit"]["endpoint"])
        audits.append(raw["checks"])
        for side, records in raw["scores"].items():
            check(len(records) == 2, "both crossings")
            for idx, row in enumerate(records):
                decisions[tag+"-"+side+"-"+str(idx)] = compare(row, 4*rate, n//8+idx)
        group = [v for k, v in decisions.items() if k.startswith(tag+"-")]
        stat = inventory(group)
        by_case[tag] = stat
        print(tag, "work", stat["work"]["total"], "applied", stat["corrected"],
              "variance change", stat["variance"]["change"], "errors", stat["failures"])
    check(len(decisions) == 24 and endpoint <= TOL and repeat <= TOL, "native reproduction")
    checks = combine(audits)
    check(sum(checks["status"].values()) == sum(checks["trial_status"].values()) == pairs
          and checks["change"]["closure"] <= TOL, "one-step accounting")
    for mode in ("native", "trial"):
        data = checks[mode]
        check(max(data["residual"].values()) <= TOL and data["residual"]["work"] <= 1e-14
              and min(data["minimum"].values()) > 0 and data["peak"]["iterations"] <= 32
              and data["peak"]["delta"] <= 5e-13 and data["peak"]["reflection"] <= 1e-10,
              "native limits")
    stats = inventory(list(decisions.values()))
    check(stats["prior_mixed"] == 694 and dict(stats["requested"]) == {"0": 540, "-1": 4},
          "frozen comparison")
    passed = stats["passed"] == len(decisions)
    audit = dict(pairs=pairs, frames=frames, endpoint=endpoint, repeat=repeat, checks=checks)
    print("qualified one-step comparison", passed, "audit", audit)
    for k, v in stats.items():
        print(k, v)
    # Live trajectories were never authorized by this protocol.
    save("summary.json", dict(qualified=passed, live=False, audit=audit, statistics=stats,
                              groups=by_case, comparisons=decisions))


if __name__ == "__main__":
    main()
