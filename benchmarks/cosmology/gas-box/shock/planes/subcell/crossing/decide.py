"""One strict comparison per side and complete interval. No cancellation across limits."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from piece import TOL, check, save


def read(name, digest=None):
    raw = Path(name+".json").read_bytes()
    if digest is not None:
        check(sha256(raw).hexdigest() == digest, "case digest "+name)
    return json.loads(raw)


def receipts(name, expected):
    bundle = read(name)
    check(bundle["cpu"] == bundle["threads"] == 1 and bundle["memory"] == "2Gi", name)
    check(set(bundle["runs"]) == set(expected), "inventory "+name)
    for tag, job in bundle["runs"].items():
        check("status 0\n" in job["receipt"], "execution "+tag)
        check(sha256(job["progress"].encode()).hexdigest() == job["output_sha256"]
              and job["output_sha256"]+"  progress" in job["receipt"], "receipt "+tag)
        if name == "controls":
            check(job["progress"].startswith("PASS "+tag), "control "+tag)
        elif name == "methods":
            check("test result: ok. 1 passed; 0 failed" in job["progress"]
                  and job["args"][2] in job["progress"], "method "+tag)
        else:
            check(job["outputs"][tag+".json"]+"  summary.json" in job["receipt"]
                  and "MATCH "+tag+" " in job["progress"], "case "+tag)
    return bundle["runs"]


def percent(a, b):
    check(a >= 0 and b > 0, "relative error")
    return 100*(a/b-1)


def compare(row, method, rate):
    check(row["peak"] <= TOL and row["samples"] == 4*rate and len(row["quarters"]) == 4,
          "complete ledger")
    native = row["profile"]["native"]
    proposed = row["profile"][method]
    work = row["work"]
    total, jump = work["total"], work["crossing"]
    failures = []
    if not work["changed"][method]:
        failures.append("no crossing")
    if total[method] >= total["native"]:
        failures.append("work")
    failures.extend(k for k in native if proposed[k] > native[k]+TOL)
    changes = {k: percent(proposed[k], native[k]) for k in native}
    changes["work"] = percent(total[method], total["native"])
    changes["crossing"] = percent(jump[method], jump["native"])
    quarters = []
    for q in row["quarters"]:
        values = q["total"]
        check(sum(q["reasons"][method].values()) == rate, "phase inventory")
        quarters.append(dict(changed=q["changed"][method],
                             work=percent(values[method], values["native"])))
    return dict(percent=changes, failures=failures, corrected=work["changed"][method],
                offsets=work["offsets"][method], reasons=work["reasons"][method], quarters=quarters)


def limits(series):
    return [min(series), max(series)]


def range_report(rows, method):
    scored = [row[method] for row in rows]
    changes = {k: limits([v["percent"][k] for v in scored]) for k in scored[0]["percent"]}
    status = Counter(k for v in scored for k in v["failures"])
    quarters = [dict(corrected=limits([v["quarters"][q]["changed"] for v in scored]),
                     work=limits([v["quarters"][q]["work"] for v in scored]))
                for q in range(4)]
    return dict(failure_counts=status, passes=sum(not v["failures"] for v in scored),
                changes=changes, corrected=limits([v["corrected"] for v in scored]),
                offsets=sum((Counter(v["offsets"]) for v in scored), Counter()),
                reasons=sum((Counter(v["reasons"]) for v in scored), Counter()), quarters=quarters)


def main():
    tags = [f"collision-{n}-{r}" for n in (64, 128, 256) for r in (16, 32)]
    receipts("controls", ("flux", "sharp", "fallback", "fractional", "complete", "translated",
                          "degenerate"))
    receipts("methods", ("grid", "boost", "impulses"))
    jobs = receipts("cases", tags)
    results, ledger, component = {}, {}, []
    for tag in tags:
        _, size, cadence = tag.split("-")
        n, rate = int(size), int(cadence)
        raw = read(tag, jobs[tag]["outputs"][tag+".json"])
        a = raw["audit"]
        check(raw["tag"] == tag and a["original_pairs"] == 33 and a["matched_steps"] == 8*rate
              and a["frame_count"] == 8*rate+1 and a["common_frames"] == 1+2*(256//n),
              "restart inventory")
        check(set(raw["scores"]) == {"plus", "minus"}, "both sides")
        ledger[tag] = a
        for side, records in raw["scores"].items():
            check(len(records) == 2, "two intervals")
            for offset, row in enumerate(records):
                check(row["index"] == n//8+offset, "material index")
                name = tag+"-"+side+"-"+str(offset)
                scores = {k: compare(row, k, rate) for k in ("midpoint", "material")}
                scores["peak"] = row["peak"]
                results[name] = scores
                comp = row["component"]
                component.append(comp)
                if side == "plus":
                    v = scores["material"]
                    print(name, "corrected", v["corrected"], v["failures"],
                          {k: round(x, 4) for k, x in v["percent"].items()})
    check(len(results) == 24, "collision count")
    statistics = {k: range_report(list(results.values()), k) for k in ("midpoint", "material")}
    advance = statistics["material"]["passes"] == len(results)
    comparison = dict(max_energy=max(a["max_energy"] for a in ledger.values()),
                      max_exchange=max(a["max_exchange"] for a in ledger.values()),
                      max_closure=max(v["peak"] for v in results.values()),
                      matched_steps=sum(a["matched_steps"] for a in ledger.values()),
                      common_frames=sum(a["common_frames"] for a in ledger.values()))
    strips = {}
    for typ in ("measured", "predicted"):
        strips[typ] = {}
        for key in ("dd", "uu", "ud", "du"):
            values = [c[typ][key] for c in component if key in c[typ]]
            if values:
                strips[typ][key] = dict(count=sum(v["count"] for v in values),
                                        losses=sum(v["losses"] for v in values),
                                        min_ds=min(v["min_ds"] for v in values),
                                        max_ds=max(v["max_ds"] for v in values))
    pressures = [c["unfiltered"] for c in component if c["unfiltered"]["count"]]
    raw_range = ([min(p["min_pressure"] for p in pressures),
                  max(p["max_pressure"] for p in pressures)] if pressures else None)
    physics = dict(transfers=strips, raw_pressure_range=raw_range,
                   observed_transitions=sum(2*a["matched_steps"] for a in ledger.values()),
                   mixed_losses=sum(c["mixed_losses"] for c in component),
                   material_losses=sum(c["material_losses"] for c in component),
                   supported=sum(c["supported"] for c in component),
                   midpoint_variance_ratio=limits([(p["after"]["between"]+p["after"]["within"])/
                                                  p["exact_variance"] for c in component
                                                  for p in c["landmarks"] if p["phase"] == .5]))
    for tag in tags:
        sample = [v for k, v in results.items() if k.startswith(tag+"-")]
        stat = range_report(sample, "material")
        print(tag, "material", stat["corrected"], "changes in %",
              {k: [round(x, 4) for x in bounds] for k, bounds in stat["changes"].items()})
    print("advance", advance, comparison)
    print("ranges", statistics)
    print("components", physics)
    save("summary.json", dict(advance=advance, audit=comparison, components=physics,
                              statistics=statistics, results=results))


if __name__ == "__main__":
    main()
