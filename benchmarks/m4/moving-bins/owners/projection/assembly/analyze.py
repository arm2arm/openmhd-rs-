"""Audit owner-local assembly against complete matrices and serial checkpoints."""
import argparse
from copy import deepcopy
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from audit import require
from halo.verify import halos, segment, stats
from projection.metric.analyze import pack as base_pack, profile, reference, summarize as base_summary
from projection.relay.analyze import placement, read


def pack(folder):
    run = base_pack(folder)
    for name, part in run["runs"].items():
        for r, row in enumerate(part["reports"]):
            lines = (folder / f"{name}-{r}.log").read_text().splitlines()
            row["matrix"] = [s for s in lines if s.startswith("MATRIX ")]
    return run


def schedule(phase, ranks):
    if phase == "measure":
        modes = ("metric", "assembly")
        return {f"{mode}{i}": (mode, ranks, 16//ranks) for i in range(4)
                for mode in (modes if i % 2 == 0 else modes[::-1])}
    cases = {"serial": ("forced", 1, 1)}
    if phase == "irregular":
        cases["assembly"] = ("assembly", 4, 2)
    if phase in ("wave", "gas"):
        cases.update(metric=("metric", 8, 2), assembly=("assembly", 8, 2),
                     forced=("assembly-force", 8, 2), prefix=("assembly", 4, 2),
                     restart=("assembly", 8, 2))
    return cases


def assembled(part, name, problem, complete, ticks, ledger, width, n, nf):
    start = 2 if name == "restart" else 0
    stop = 2 if name == "prefix" else len(ticks)
    ranks = part["ranks"]
    local = part["policy"].startswith("assembly")
    entries = [[] for _ in range(stop-start)]
    actual = extra = 0
    original = deepcopy(part)
    original["policy"] = "metric-force" if name == "forced" else "metric"
    for r, (row, old) in enumerate(zip(part["reports"], original["reports"], strict=True)):
        require(len(row["matrix"]) == stop-start, "assembly extent")
        charge = {}
        for k, line in enumerate(row["matrix"], 1):
            tag, owner, step, partial, nr, nc, fits = line.split()
            restricted = local and (k+start) % width != 0
            require(tag == "MATRIX" and (int(owner), int(step), int(partial)) ==
                    (r, k, int(restricted)), "wrong matrix stage")
            stored = tuple(map(int, (nr, nc, fits)))
            require(0 < stored[0] <= n*n and 0 < stored[1] <= n*n and
                    (0 < stored[2] <= n if problem == "wave" else stored[2] == 0), "entry counts")
            entries[k-1].append(stored)
            # One MPI packet per rank for the global diagonal peak.
            # Count (8), ordinal (8), validity (1), length (8), binary64 (8).
            if restricted:
                charge[k] = (ranks-1)*33
        paid = sum(charge.values())
        extra += paid
        actual += stats(row, r)["COST"][0][-1]
        # Audit all unchanged terms and checkpoint work using the exact
        # previous measurement code. Preserve the measured data.
        for j, line in enumerate(row["stats"]):
            tokens = line.split()
            if tokens[0] == "ROUTE":
                tokens[-2] = str(int(tokens[-2])-charge.get(int(tokens[2]), 0))
            elif tokens[0] == "COST":
                tokens[-1] = str(int(tokens[-1])-paid)
            old["stats"][j] = " ".join(tokens)

    stored_total = fit_total = largest = 0
    for tick, stage in enumerate(entries, start+1):
        nr, nc, fitted = map(sum, zip(*stage, strict=True))
        require(nr == nc and len(stage) == ranks, "transpose mismatch")
        if not local or tick % width == 0:
            require(len(set(stage)) == 1 and stage[0][2] == (n if problem == "wave" else 0),
                    "incomplete full matrix")
            require(complete.setdefault(tick, stage[0][0]) == stage[0][0], "baseline changed")
        elif problem != "irregular":
            require(nr == complete[tick], "incomplete distributed matrix")
            if problem == "wave":
                require(n <= fitted < n*ranks, "no reduction in trace fits")
        if tick % width:
            stored_total += nr + nc
            fit_total += fitted
            largest = max(largest, max(a+b for a, b, _ in stage))
    result = profile(original, name, ticks, ledger, width, n, nf)
    require(result["total_bytes"]+extra == actual, "unexplained assembly traffic")
    result.update(total_bytes=actual, advance_bytes=result["advance_bytes"]+extra, scale_bytes=extra,
                  matrix_entries=stored_total, gas_fits=fit_total, peak_local_entries=largest)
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
        ranks = parts["metric0"]["ranks"]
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
    complete = {}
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
                        for k in ("phase", "field", "screen", "predict", "vectors", "matrix")), "MPI in serial")
            result[key] = segment(part, key, "forced", *args)
            continue
        if key != "prefix":
            require(pins == assigned, "unused CPUs")
        result[key] = assembled(part, key, problem, complete, *args)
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
                    and base["screen"] == trial["screen"] and base["field"] == trial["field"] and
                    all(x[k] == y[k] for k in ("PLAN", "CLOSE", "WRITE")), "changed work or fields")
            require(halos(base, r) == halos(trial, r),
                    "changed projection or gas payload")
    return result


def summarize(run, results):
    summary = base_summary(run, results)
    for policy, row in summary.items():
        if policy == "serial":
            continue
        samples = [results[k] for k, part in run["runs"].items()
                   if part["policy"] == policy and k not in ("prefix", "restart")]
        for k in ("matrix_entries", "gas_fits", "peak_local_entries", "scale_bytes"):
            require(len({s[k] for s in samples}) == 1, "variable assembly work")
            row[k] = samples[0][k]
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
