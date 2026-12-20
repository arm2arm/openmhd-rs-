"""Standard-library reduction of the interlaced moving-mesh controls."""
from math import isfinite
from statistics import median

from package_interlaced import case, digest
from live_checkpoint import inspect_state
from verify_density import history
from verify_live import fit_records
from verify_owners import ledger, require

# Independent quadrature of the initial mass and momentum in the original
# NumPy reader (CPython 3.10.20, nnewl2 job 7077). The host Python 3.12
# reader differs in the last bits. Always check both references.
INITIAL_REPORT = (1.0000351903228737, 0.013616244013002776,
                  0.003216659423005674, 0.028799866615002192)


def timings(blob, team):
    costs = {}
    rows = blob.decode("ascii").splitlines()
    require(len(rows) == 80, "timing census")
    for row in rows:
        tag, *items = row.split()
        t, k, trial, paired, calls, ns = map(int, items)
        key = k, trial, paired
        require(tag == "TIME" and t == team and k in (1, 3) and paired in (0, 1)
                and 0 <= trial < 20 and calls == 256 and ns > 0 and key not in costs,
                "timing identity")
        costs[key] = ns/calls/1000
    result = {}
    for k in (1, 3):
        one, two = [[costs[k, trial, p] for trial in range(20)] for p in (0, 1)]
        result[k] = (median(one), median(two), median(y/x for x, y in zip(one, two, strict=True)))
    return result


def census(trace, native, law, clock, pilot, executable):
    lines = trace.decode("ascii").splitlines()
    records = [s for s in lines if s.startswith("DENSITY ")]
    summary = history(records, pilot=pilot)
    blocks = summary["blocks"]
    fits = fit_records([s for s in lines if s.startswith("FIT ")], 8, blocks)
    band = int(law[-1]), law.startswith("pair")
    state = inspect_state(native, 8, True, clock == "fine", blocks, executable,
                          band=band, include_joint=True)
    # inspect_state has already required the local independent reconstruction
    # to pass. Recompute the saved diagnostic exactly against its own origin.
    joint = state.pop("joint")
    defect = max(abs(x-y) for x, y in zip(joint, INITIAL_REPORT, strict=True))
    require(defect < 1e-10, "report joint conservation")
    state["joint_defect"] = defect
    return summary, fits, state


def inspect(runs, reports, i, data, executable):
    law, clock = case(i)
    trace = data[f"full-{i}.txt"]
    result = {}
    for name, length in (("pilot", 1), ("full", 16)):
        key = f"{name}-{i}"
        raw = data[key+".restart"]
        text = trace[:trace.index(b"FRAME 1 ")] if length == 1 else trace
        record = runs[key]
        require(record["ranks"] == 1 and record["threads"] == (1 if length == 1 else 4)
                and record["trace"] == digest(text) and record["restart"] == digest(raw),
                "job hashes or team")
        summary, fits, state = census(text, raw, law, clock, length == 1, executable)
        frames = []
        for j in range(length):
            row = reports[17*i+(0 if length == 1 else 1+j)]
            require(row["state"] == state, "derived checkpoint state")
            require(row["stop"] == ("one" if length == 1 else "end") and row["index"] == j
                    and row["law"] == law and row["clock"] == clock
                    and row["trace"] == record["trace"] and row["restart"] == record["restart"],
                    "field report binding")
            require(0 <= row["quadrature"] <= 1e-10
                    and set(row["results"]) == {"volume", "transport"}, "quadrature")
            for metrics in row["results"].values():
                require(len(metrics["checks"]) == 6 and all(0 <= x <= 1e-10 for x in metrics["checks"])
                        and all(isfinite(metrics[k]) and metrics[k] >= 0 for k in ("gas", "dm", "binding")),
                        "field checks")
            frames.append(row["results"])
        if length == 1:
            first = frames[0]
        else:
            require(first == frames[0], "opening field")
            result = dict(state=state, history=summary, fits=fits, frames=frames)
    return result


def owners(data, runs, blocks):
    trace = data["full-0.txt"]
    split = trace.index(b"FRAME 1 ")
    for key, workers, ranks, expected, endpoint in [
        ("repeat-0", 4, 1, trace[:split], "pilot"),
        ("serial-0", 1, 1, trace, "full"),
        ("resume-0", 4, 1, trace[split:], "full"),
        ("mpi-0", 1, 2, data["mpi-0.txt"], "pilot"),
        ("direct-0", 2, 2, data["direct-0.txt"], "full"),
    ]:
        r = runs[key]
        require((r["threads"], r["ranks"], r["trace"], r["restart"]) ==
                (workers, ranks, digest(expected), digest(data[endpoint+"-0.restart"])),
                "layout or rank restart")
    stats = []
    for key, steps in (("mpi-0", 1), ("direct-0", 16)):
        lines = data[key+".txt"].decode("ascii").splitlines()
        a = [s for s in lines if not s.startswith("OWNER ")]
        b = [s for s in trace.decode("ascii").splitlines() if s.startswith(("FIT ", "DENSITY "))]
        require(a == b[:2*steps], "MPI history")
        sizes = {i: blocks[i//4]["cells"] for i in range(4*steps)}
        stats.append(ledger([s for s in lines if s.startswith("OWNER ")], 2, sizes))
    require(stats[0]["windows"] == stats[1]["windows"][:4], "MPI prefix")
    return stats[1]


def tables(results, performance):
    lines = ["| Particle rule | Gravity | Peak gas | Peak dark matter | Peak binding | Energy change during evolution |",
             "| --- | --- | ---: | ---: | ---: | ---: |"]
    for i, result in enumerate(results):
        law, clock = case(i)
        frames = [f["transport"] for f in result["frames"]]
        peak = [max(f[k] for f in frames) for k in ("gas", "dm", "binding")]
        change = result["history"]["sum_evolution"]
        lines.append(f"| {law} | {clock} | " + " | ".join(f"{p:.6g}" for p in peak)
                     + f" | {change:+.5e} |")
    lines += ["", "| Workers | K | Single, µs | Pair, µs | Paired time ratio |",
              "| ---: | ---: | ---: | ---: | ---: |"]
    for t in (1, 4):
        for k in (1, 3):
            a, b, ratio = performance[t][k]
            lines.append(f"| {t} | {k} | {a:.2f} | {b:.2f} | {ratio:.3f} |")
    return "\n".join(lines)
