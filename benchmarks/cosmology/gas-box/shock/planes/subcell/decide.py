"""Apply the registered all-sides decision. A negative scientific result is still a valid replay."""
from collections import Counter
import gzip
from hashlib import sha256
from math import fsum
import json
from pathlib import Path

from piece import TOL, check, save


def read(name, expected=None):
    raw = Path(name+".json").read_bytes()
    if expected is not None:
        check(sha256(raw).hexdigest() == expected, "case digest "+name)
    return json.loads(raw)


def receipts(name, expected):
    bundle = read(name)
    check(bundle["cpu"] == bundle["threads"] == 1 and bundle["memory"] == "2Gi", name)
    check(set(bundle["runs"]) == set(expected), "inventory "+name)
    for tag, job in bundle["runs"].items():
        check(job["args"][-1] == tag and "status 0\n" in job["receipt"], "execution "+tag)
        check(sha256(job["progress"].encode()).hexdigest() == job["output_sha256"]
              and job["output_sha256"]+"  progress" in job["receipt"], "receipt "+tag)
        if name == "controls":
            check(job["progress"].startswith("PASS "+tag), "control "+tag)
    return bundle["runs"]


def sheet(tag, side, row):
    a, b = row["primal"], row["observable"]
    peak = max(row["agreement"], row["moments"]["closure"],
               a.get("closure", 0.), b.get("closure", 0.))
    check(peak <= TOL, "sheet closure")
    fails = []
    if tag.startswith("gas-4096-") and not b["supported"]:
        fails.append("missing split")
    print(tag, side, "f", row["f"], a.get("f"), b.get("f"), "energy ratios",
          a.get("available_ratio"), b.get("available_ratio"), "between", row["between_fraction"])
    return dict(failures=fails, peak=peak, native=row["f"], layer=row["i"],
                primal=a.get("f"), observable=b.get("f"), fraction_error=b.get("error"),
                fraction_between=row["between_fraction"], primal_energy_ratio=a.get("available_ratio"),
                observable_energy_ratio=b.get("available_ratio"), used_ratio=b.get("usable_ratio"))


def relative(pair):
    check(pair["parent"] > 0 and pair["split"] >= 0, "positive comparison")
    return pair["split"]/pair["parent"]-1


def collision(tag, side, row):
    n = int(tag.split("-")[1])
    cross, away, work = row["transition"], row["away"], row["work"]
    native, changed = row["profile"]["parent"], row["profile"]["split"]
    check(cross["count"] == 32 and away["count"]+32 == 32*5*n//16, "window "+tag)
    check(set(native) == set(changed) == {"density", "pressure", "velocity", "heat"}, "fields")
    peak = max(row["closure"], row["residual"])
    check(peak <= TOL, "collision closure")
    for mode in ("parent", "split"):
        check(abs(work[mode]-cross[mode]-away[mode]) <= TOL, "work inventory")
    fails = []
    if not cross["changed"]:
        fails.append("no crossing")
    if work["split"] >= work["parent"]:
        fails.append("work")
    fails.extend(k for k in native if changed[k] > native[k]+TOL)
    ratios = {k: relative(dict(parent=native[k], split=changed[k])) for k in native}
    print(tag, side, "work", round(100*relative(work), 5), "cross/away", cross["changed"],
          away["changed"], "profile %", {k: round(100*x, 5) for k, x in ratios.items()},
          "failed", fails)
    return dict(failures=fails, peak=peak, changes=ratios, work=relative(work),
                crossing=relative(cross), away=relative(away), corrected=cross["changed"],
                elsewhere=away["changed"], peak_away_pressure_change=away["peak_abs_pressure_change"],
                crossing_reasons=cross["reasons"])


def phases(tag, frames, score):
    """Describe the sampling phase and location of changed work. No new limit."""
    n, rate = map(int, tag.split("-")[1:])
    offsets, placement, exact = Counter(), {}, Counter()
    measures = {}
    check(len(frames) == 32, "frame inventory")
    for j, frame in enumerate(frames, 1):
        check(frame["step"] == j*n*rate//32, "sample clock")
        rows = frame["rows"]
        target, = [r for r in rows if r["crossing"]]
        key = str(target["exact"])
        exact[key+" "+target["status"]] += 1
        check(abs(target["i"]+target["exact"]-j*n/128) <= TOL, "crossing position")
        for r in rows:
            if r["dp"] != 0:
                offset = r["i"]-target["i"]
                offsets[offset] += 1
                placement.setdefault(offset, []).append(r["dp"])
            measures.setdefault(key, []).append(r)
    check(offsets[0] == score["corrected"] and sum(offsets.values()) ==
          score["corrected"]+score["elsewhere"], "changed pressure inventory")
    by_phase = {}
    for key, cells in measures.items():
        by_phase[key] = dict(work_delta=fsum(abs(r["split"]-r["expected"]) -
                                              abs(r["parent"]-r["expected"]) for r in cells),
                             crossing_delta=fsum(abs(r["split"]-r["expected"]) -
                                                  abs(r["parent"]-r["expected"])
                                                  for r in cells if r["crossing"]),
                             heat_delta=fsum((r["profile"]["split"]["heat"] -
                                              r["profile"]["parent"]["heat"])/n for r in cells))
    offsets = {str(k): dict(count=len(v), low=min(v), high=max(v)) for k, v in placement.items()}
    return dict(transitions=exact, offsets=offsets, by_phase=by_phase)


def main():
    sheets = [f"gas-{n}-{a}" for n in (2048, 4096) for a in ("1.20", "1.35", "1.50")]
    shocks = [f"collision-{n}-{r}" for n in (64, 128, 256) for r in (16, 32)]
    receipts("controls", ("flux", "sharp", "fallback", "fractional"))
    jobs = receipts("cases", sheets+shocks)
    rows, failures = {}, {}
    residual, closure, pairs = 0., 0., 0
    for tag in sheets+shocks:
        raw = read(tag, jobs[tag]["outputs"][tag+".json"])
        check(raw["tag"] == tag and set(raw["sides"]) == {"plus", "minus"}, "identity")
        if tag in shocks:
            check(raw["audit"]["passed"] and raw["audit"]["pairs"] == 33, "ledger")
            pairs += raw["audit"]["pairs"]
            archive = tag+".frames.json.gz"
            blob = Path(archive).read_bytes()
            check(sha256(blob).hexdigest() == jobs[tag]["outputs"][archive], "frame digest")
            frames = json.loads(gzip.decompress(blob))
        for side, row in raw["sides"].items():
            key = tag+"-"+side
            verdict = (sheet if tag in sheets else collision)(tag, side, row)
            if tag in shocks:
                verdict["phase"] = phases(tag, frames[side], verdict)
            rows[key] = verdict
            if verdict["failures"]:
                failures[key] = verdict["failures"]
            residual = max(residual, row.get("residual", 0.))
            closure = max(closure, verdict["peak"])
    result = dict(advance=not failures, failures=failures, results=rows,
                  max_residual=residual, max_closure=closure, pairs=pairs)
    save("summary.json", result)
    print("advance", result["advance"], "pairs", pairs, "closure", closure,
          "impulse work residual", residual)


if __name__ == "__main__":
    main()
