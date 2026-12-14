"""Verify moving field ownership, phase timings and the complete trajectory."""
import argparse
from copy import deepcopy
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from audit import require, trace
from halo.verify import halos, segment, stats
from projection.relay.analyze import pack as pack_base, placement, read
from projection.verify import projected
from stencil.verify import predictions

PHASES = ("opening", "geometry", "prediction", "rates", "correction")
MODES = ("measured", "team", "metric")


def pack(folder):
    run = pack_base(folder)
    for name, part in run["runs"].items():
        for r, row in enumerate(part["reports"]):
            lines = (folder / f"{name}-{r}.log").read_text().splitlines()
            row["phase"] = [s for s in lines if s.startswith("PHASE ")]
            row["field"] = [s for s in lines if s.startswith("FIELD ")]
    return run


def schedule(phase, ranks):
    if phase == "measure":
        return {f"{mode}{i}": (mode, ranks, 16//ranks) for i in range(3)
                for mode in MODES[i:]+MODES[:i]}
    cases = {"serial": ("forced", 1, 1)}
    if phase == "irregular":
        cases["metric"] = ("metric", 4, 2)
    if phase in ("wave", "gas"):
        cases.update({mode: (mode, 8, 2) for mode in MODES})
        cases.update(forced=("metric-force", 8, 2), prefix=("metric", 4, 2), restart=("metric", 8, 2))
    return cases


def reference(part, problem, n):
    ledger, ticks = trace(part["reports"][0], 0, 16, False)
    end = 2**-19 if problem == "irregular" else 1/512
    nf = int(ticks[-1][4])
    require(nf > 0 and ledger[1][1] > 0 and (problem != "wave" or nf == 3*n), "reference mesh")
    for k, row in enumerate(ticks, 1):
        time, tick, scale, closes, faces, solves, rho, p, gcl, budget, residual, digest = row
        require(float(time) == k*end/16 and int(scale) == 1 << 20 and
                int(tick) == ((k-1) % 4 + 1) * (1 << 18), "physical or dyadic clock")
        require(ledger[k-1][0] == (n if k % 4 else 0) and ledger[k-1][2:] == (0, 0, 0)
                and int(closes) == (0 if k % 2 else n//2 if k % 4 else n)
                and int(solves) > 0 and 0 <= int(faces) <= nf and (k % 4 or int(faces) == nf),
                "reference schedule")
        require(all(0 < float(v) < math.inf for v in (rho, p))
                and 0 <= float(gcl) <= 1e-12 and 0 <= float(budget) <= 1e-10
                and 0 <= float(residual) <= 1e-9 and re.fullmatch("[a-f0-9]{64}", digest),
                "physical gate or image hash")
    return ticks, ledger, 4, n, nf


def profile(part, name, ticks, ledger, width, n, nf):
    start = 2 if name == "restart" else 0
    stop = 2 if name == "prefix" else len(ticks)
    ranks = part["ranks"]
    metric = part["policy"] in ("metric", "metric-force")
    workers = 1 if part["policy"] == "measured" else part["threads"]
    traffic = actual = rows = 0
    incoming = [0]*(stop-start)
    outgoing = [0]*(stop-start)
    sums = []
    # Remove only the independently measured extra field packets from
    # a private copy before passing it through the projection auditor.
    original = deepcopy(part)
    for r, (row, old) in enumerate(zip(part["reports"], original["reports"], strict=True)):
        gas, _ = predictions(row, r, start, stop, width)
        require(not row["vectors"] and len(row["phase"]) == stop-start, "phase extent")
        times = []
        for k, line in enumerate(row["phase"], 1):
            tag, owner, step, team, cells, derivative, field, *cost = line.split()
            want = gas[k][1] if metric and k in gas else n
            require(tag == "PHASE" and (int(owner), int(step), int(team), int(cells)) ==
                    (r, k, workers, n), "wrong phase identity or team")
            require(int(derivative) == int(field) == want, "operator ownership")
            if k in gas:
                rows += want
            # The Rust driver writes seconds to nine decimal places.
            # Sum integer nanoseconds so Python versions agree exactly.
            require(len(cost) == len(PHASES) and
                    all(re.fullmatch(r"[0-9]+\.[0-9]{9}", v) for v in cost), "phase duration")
            values = tuple(int(v.replace(".", "")) for v in cost)
            require(((k+start-1) % width or values[0] > 0) and values[1] > 0, "phase duration")
            times.append(values)
        sums.append([sum(v)/1_000_000_000 for v in zip(*times, strict=True)])
        (elapsed, _, _, received), = stats(row, r)["COST"]
        require(sum(sums[-1]) <= elapsed + 1e-6 and elapsed <= part["seconds"], "phase budget")
        actual += received
        h = halos(row, r)
        if not metric:
            require(not row["field"] and "moving-field" not in h, "unexpected field halo")
            continue
        extra = {}
        for k, line in zip(gas, row["field"], strict=True):
            tag, owner, step, *data = line.split()
            size, here, kept, remote, sent = map(int, data)
            root = (k+start-1) % width % ranks
            _, predicted, _, other, sent_gas = gas[k]
            require(tag == "FIELD" and int(owner) == r and int(step) == k and size == n and
                    here == kept == predicted and remote == (n-here if r == root else other)
                    and sent_gas <= sent <= sent_gas + here*int(r != root)
                    and sent <= here*(ranks-1), "field recipients")
            incoming[k-1] += remote
            outgoing[k-1] += sent
            extra[k] = remote*40
        cost = sum(extra.values())
        traffic += cost
        require(h.get("moving-field") == (len(gas), cost, sum(n-v[1] for v in gas.values())*40),
                "field halo volume")
        old["halo"] = [s for s in row["halo"] if "stage=moving-field " not in s]
        for j, line in enumerate(row["stats"]):
            fields = line.split()
            if fields[0] == "ROUTE":
                fields[-2] = str(int(fields[-2])-extra.get(int(fields[2]), 0))
            elif fields[0] == "COST":
                fields[-1] = str(int(fields[-1])-cost)
            old["stats"][j] = " ".join(fields)

    require(incoming == outgoing, "unbalanced field exchange")
    result = projected(original, name, ticks, ledger, width, n, nf)
    require(result["total_bytes"]+traffic == actual, "unexplained field traffic")
    result.update(total_bytes=actual, advance_bytes=result["advance_bytes"]+traffic,
                  prediction_bytes=result["prediction_bytes"]+traffic,
                  field_bytes=traffic, intermediate_rows=rows,
                  **dict(zip(PHASES, map(max, zip(*sums, strict=True)), strict=True)))
    return result


def verify(run, serial=None):
    phase, side, problem = run["phase"], run["side"], run["problem"]
    require(phase in ("wave", "gas", "irregular", "serial", "measure")
            and problem == ("wave" if phase in ("serial", "measure") else phase)
            and side == (16 if phase in ("serial", "measure") else 4 if phase == "irregular" else 8),
            "fixture")
    require(run["runner"] == hashlib.sha256((HERE/"run.py").read_bytes()).hexdigest() and
            re.fullmatch("[a-f0-9]{40}", run["source"]) and
            re.fullmatch("[a-f0-9]{64}", run["binary"]), "runner, source or binary")
    assigned = placement(run)
    parts = run["runs"]
    if phase == "measure":
        require(serial["phase"] == "serial" and serial["job"] == run["reference"] and
                all(serial[k] == run[k] for k in ("side", "runner", "source", "binary", "toolchain")),
                "serial reference")
        ranks = parts["measured0"]["ranks"]
        require(ranks in (4, 8), "rank count")
        ref = serial["runs"]["serial"]
    else:
        ranks = 1
        ref = parts["serial"]
    args = reference(ref, problem, side**3)
    expected = schedule(phase, ranks)
    require(list(parts) == list(expected) and
            {k: (v["policy"], v["ranks"], v["threads"]) for k, v in parts.items()} == expected,
            "comparison matrix or order")
    result = {}
    anchor = None
    for key, raw in parts.items():
        part = deepcopy(raw)
        pins = set()
        for row in part["reports"]:
            mask = {(row["node"], cpu) for cpu in row["cpus"]}
            require(len(mask) == len(row["cpus"]) == part["threads"] and mask <= assigned and
                    not mask & pins, "CPU placement")
            pins.update(mask)
            # Pass one distinct CPU per rank to the existing numerical auditor
            # after checking the whole team above.
            row["cpus"] = row["cpus"][:1]
        if key == "serial":
            require(all(not row[k] for row in part["reports"]
                        for k in ("phase", "field", "screen", "predict", "vectors")), "MPI in serial")
            result[key] = segment(part, key, "forced", *args)
            continue
        if key != "prefix":
            require(pins == assigned, "unused CPUs")
        result[key] = profile(part, key, *args)
        if key in ("forced", "prefix", "restart"):
            continue
        cuts = result[key]["cuts"]
        # These fixtures keep their original permanent IDs. Only the wave
        # switches the fine half at the opening of the third window.
        recuts = [j for j, (_, _, _, moved) in enumerate(cuts, 1) if moved]
        require(recuts == ([3] if problem == "wave" else []), "unexpected repartition")
        if anchor is None:
            anchor = part["reports"]
        for r, (base, trial) in enumerate(zip(anchor, part["reports"], strict=True)):
            x, y = stats(base, r), stats(trial, r)
            require(base["trace"] == trial["trace"] and base["predict"] == trial["predict"]
                    and base["screen"] == trial["screen"] and
                    all(x[k] == y[k] for k in ("PLAN", "CLOSE", "WRITE")), "changed work or fields")
            require({k: v for k, v in halos(base, r).items() if k != "moving-field"} ==
                    {k: v for k, v in halos(trial, r).items() if k != "moving-field"},
                    "changed projection or gas payload")
    return result


def summarize(run, results):
    summary = {}
    for policy in sorted({part["policy"] for part in run["runs"].values()}):
        samples = [results[k] for k, part in run["runs"].items()
                   if part["policy"] == policy and k not in ("prefix", "restart")]
        if not samples:
            continue
        row = dict(trials=len(samples), ranks=samples[0]["ranks"],
                   peak_kib=max(s["peak_kib"] for s in samples))
        for k in ("seconds", "max_advance_seconds", *PHASES):
            if k in samples[0]:
                row[k] = median(s[k] for s in samples)
        for k in ("advance_bytes", "vector_bytes", "field_bytes", "intermediate_rows",
                  "prediction_bytes", "total_bytes", "actions", "products", "corner_count"):
            if k in samples[0]:
                require(len({s[k] for s in samples}) == 1, "variable workload")
                row[k] = samples[0][k]
        if samples[0].get("cuts"):
            cuts = samples[0]["cuts"]
            require(all(s["cuts"] == cuts for s in samples), "variable ownership")
            row["placement"] = [dict(previous=prev, proposed=trial, peak=peak, changed=count)
                                for prev, trial, peak, count in cuts]
        summary["serial" if policy == "forced" else policy] = row
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--pack", nargs="+", type=Path)
    options = parser.parse_args()
    if options.pack:
        options.data.mkdir(exist_ok=True, parents=True)
        for folder in options.pack:
            run = pack(folder)
            body = json.dumps(run, separators=(",", ":"), allow_nan=False).encode()
            (options.data / f"{run['job']}.json.gz").write_bytes(gzip.compress(body, mtime=0))
    runs = [read(f) for f in sorted(options.data.glob("*.json.gz"))]
    serial = next((r for r in runs if r["phase"] == "serial"), None)
    for run in runs:
        result = verify(run, serial)
        print(json.dumps(dict(job=run["job"], summary=summarize(run, result)), allow_nan=False))


if __name__ == "__main__":
    main()
