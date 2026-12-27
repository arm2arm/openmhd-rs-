#!/usr/bin/env python3
"""Compare in-place and reassembled expansion sources on the longest-side ladder."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

RESET = Path(__file__).resolve().parents[1]
if (RESET / "extent.py").exists():
    sys.path[:0] = [str(RESET), str(RESET.parent)]
import check
from check import require
import extent
import native
import time_split


RESET_SHA = "70e8e60246b7592e709c34ac5a973f048c32cf58b1731a47ad0e5bb27ff24211"
SOURCE = {"rejects_incompatible_sources_atomically": "",
          "nonuniform_field_scalar_and_work": "SOURCE",
          "native_restart_preserves_expansion": "RESTART"}
KINDS = {"volume": "", "extent": "extent_"}
CASES = {"live_" + case: "magnetic_expansion" for case in extent.SPECS}
CASES.update({prefix + key: "fixed_expansion" for prefix in KINDS.values() for key in SOURCE})
EXPAND = ("n", "j", "a", "tau", "cfl", "mass", "px", "py", "pz", "delta", "work",
          "div_ls", "div_mean", "div_limited")


def inventory(meta):
    binaries = {key: meta["binaries"][key] for key in set(CASES.values())}
    require(all(re.fullmatch("[a-f0-9]{64}", digest) for digest in binaries.values())
            and len(set(binaries.values())) == 2 and re.fullmatch("[a-f0-9]{40}", meta["revision"])
            and meta["profile"] == "release" and meta["lto"] == "off"
            and meta["codegen_units"] == 16, "build identity")
    jobs = meta["runs"]
    actual = {name for name, run in jobs.items()
              if name in CASES or run["inputs"].get("solver") in binaries.values()
              or (run["args"][:1] == ["./solver"] and len(run["args"]) >= 2
                  and run["args"][1] in CASES)}
    require(actual == CASES.keys() and len({jobs[k]["name"] for k in actual}) == len(actual),
            "missing or duplicated source or wave workflow")
    return binaries


def packet(directory, meta, name, markers):
    path = directory / (name + ".txt")
    raw = path.read_bytes()
    job = meta["runs"][name]
    extent.receipt(job, meta["binaries"][CASES[name]], name, raw)
    rows = list(check.records(path, name, markers))
    lines = [line for line in raw.decode("ascii").splitlines() if line]
    require(len(lines) == len(rows) + 3 and lines[0] == "running 1 test"
            and lines[-2].removeprefix(f"test {name} ... ") == "ok"
            and lines[-1].startswith("test result: ok."), name + ": stray output")
    return rows


def source_checks(data):
    work, expected, inverse, pressure, field = data["SOURCE"]
    last, restarted, residual = data["RESTART"]
    require(all(math.isfinite(x) for row in data.values() for x in row), "invalid source numbers")
    checks = dict(work=work > 0 and abs(work-expected) < 1e-12,
                  inverse=abs(work+inverse) < 1e-12,
                  pressure=0 <= pressure < 1e-10, field=0 <= field < 1e-12,
                  restart_time=last == 2/1024, restart_work=restarted > 0,
                  restart_budget=abs(residual) < 1e-12)
    return dict(records=data, checks=checks, passed=all(checks.values()))


def sources(directory, meta):
    controls = {}
    for kind, prefix in KINDS.items():
        data = {}
        for case, marker in SOURCE.items():
            name = prefix + case
            rows = packet(directory, meta, name, ("SOURCE ", "RESTART "))
            require([tag for tag, _ in rows] == ([marker] if marker else []), name + ": source rows")
            if marker:
                data[marker] = rows[0][1]
        controls[kind] = source_checks(data)
        if kind == "volume" and controls[kind]["passed"]:
            require(native.sources(directory) == data, "original source reader mismatch")
    return controls


def prerequisite():
    # Historical readers and receipts are required only for archive replay.
    # The harmonic reader also checks the unrepaired native comparison failed.
    import harmonic
    require(harmonic.analyze(RESET.parent / "harmonic")["passed"], "harmonic repair prerequisite")
    raw = (RESET / "results.json").read_bytes()
    require(sha256(raw).hexdigest() == RESET_SHA, "changed reset report")
    saved = json.loads(raw, object_pairs_hook=extent.unique)
    replay = extent.review(RESET / "rows")
    # Bind the original bytes and recheck all verdicts using this Python's
    # math library. Last-bit identity of derived trigonometric norms is unnecessary.
    for key in ("manifest", "revision", "binary", "historical"):
        require(saved[key] == replay[key], "changed reset provenance or legacy decision")
    for result in (saved, replay):
        require(result["passed"] and result["extent"]["passed"] and not result["volume"]["passed"]
                and result["volume"]["individual_pass"] and result["volume"]["clocks_pass"],
                "reset prerequisite or recorded volume failures")
    for method in extent.METHODS:
        for clock in extent.CLOCKS:
            a, b = [v[method]["ladders"][clock] for v in (saved, replay)]
            require(all(a[key] == b[key] for key in ("varying", "fixed", "passed")),
                    "changed ladder decisions")
        for case in extent.SPECS:
            a, b = [v[method]["cases"][case] for v in (saved, replay)]
            require(all(a[key] == b[key] for key in ("n", "side", "intervals", "archived_sha256",
                                                      "output_sha256")), "changed reset inputs")
    return saved


def continuation(case, rows):
    """Match the report for the independently resumed state at every closing boundary."""
    n, side, steps, limit = extent.SPECS[case]
    block = ["SOLVE", "EXPAND"] if limit else ["TRANSVERSE", "SOLVE", "EXPAND"]
    schedule = block * (steps//2) + (["CONTINUE"] + block) * (steps//2)
    require([tag for tag, _ in rows] == schedule + ["MODE"] * (n * side**2 if limit else 0),
            case + ": continuation order")
    resumed = [v for tag, v in rows if tag == "CONTINUE"]
    history = [v for tag, v in rows if tag == "EXPAND"]
    for j, current in enumerate(resumed, steps//2 + 1):
        output = history[j-1]
        require(current == [j, output[3], output[2], output[10]], f"{case}: restart at {j}")
    solve = extent.diagnostics("extent", case, [row for row in rows if row[0] != "CONTINUE"])
    return history, len(resumed), solve


def compare(now, before, live, reset):
    require(len(now) == len(before) > 0 and all(len(row) == len(EXPAND) for row in now+before),
            "incomplete EXPAND pair")
    changes = {field: max(abs(a[i]-b[i]) for a, b in zip(now, before))
               for i, field in enumerate(EXPAND)}
    largest = max(changes.values())
    require((live is None) == (reset is None), "unpaired wave")
    shifts = None
    if live is not None:
        require(live[1] == reset[1] and len(live[0]) == len(reset[0]) == len(reset[1]) == 2,
                "incompatible exact wave vectors")
        shifts = list(map(check.relative_difference, live[0], reset[0], reset[1]))
    rows_pass = largest < 1e-10
    waves_pass = shifts is None or max(shifts) < 1e-8
    return dict(expand_changes=changes, max_row_change=largest, relative_changes=shifts,
                rows_pass=rows_pass, waves_pass=waves_pass, passed=rows_pass and waves_pass)


def history(directory, meta, case):
    n, side, steps, limit = extent.SPECS[case]
    name, previous = "live_" + case, "extent_" + case
    records = packet(directory, meta, name, extent.PHYSICAL + ("SOLVE ", "CONTINUE "))
    rows, resumed, solve = continuation(case, records)
    options = dict(spec=(n, steps, limit), side=side)
    report, wave = check.check(directory, name, **options)
    _, reference = check.check(RESET / "rows", previous, **options)
    baseline = RESET / "rows" / (previous + ".txt")
    before = [v for _, v in check.records(baseline, previous, ("EXPAND ",))]
    comparison = compare(rows, before, wave, reference)
    peak = dict(mass=max(abs(row[5]-1.) for row in rows),
                momentum=max(abs(x) for row in rows for x in row[6:9]),
                energy=max(abs(row[9]-row[10]) for row in rows))
    job = meta["runs"][name]
    report.update(n=n, side=side, intervals=steps, resumed_steps=resumed, solve=solve,
                  peak_absolute=peak, final_work=rows[-1][10], final_energy_change=rows[-1][9],
                  comparison=comparison, archived_sha256=job["archived_sha256"],
                  output_sha256=job["output_sha256"],
                  passed=solve["residual_pass"] and report.get("wave_pass", True) and comparison["passed"])
    return report, wave


def review(directory):
    raw = (directory / "provenance.json").read_bytes()
    meta = json.loads(raw, object_pairs_hook=extent.unique)
    binaries = inventory(meta)
    old = prerequisite()
    controls = sources(directory, meta)
    cases, samples, waves = {}, {}, {}
    for case in extent.SPECS:
        report, sample = history(directory, meta, case)
        cases[case] = report
        if sample:
            samples[case] = sample
            name = "live_" + case
            waves[case] = time_split.wave(directory / (name + ".txt"), name, report)
    ladders = {clock: extent.ladder(cases, suffix) for clock, suffix in extent.CLOCKS.items()}
    clocks = {k: extent.clock_change(samples[k], samples[k+"_half_step"]) for k in extent.GRIDS}
    widths = {clock: time_split.contrast(waves["alfven_32_wide"+s], waves["alfven_32"+s])
              for clock, s in extent.CLOCKS.items()}
    require(all(abs(row["time"]) < 1e-13 for diff in widths.values() for row in diff.values()),
            "time map depends on strip width")
    count = dict(histories=len(cases), sources=len(SOURCE)*len(controls), waves=len(waves),
                 steps=sum(row["intervals"] for row in cases.values()),
                 resumed_steps=sum(row["resumed_steps"] for row in cases.values()))
    groups = dict(sources=controls, cases=cases, ladders=ladders, clock_changes=clocks)
    failed = [f"{group}.{key}" for group, values in groups.items()
              for key, result in values.items() if not result["passed"]]
    reset = dict(sha256=RESET_SHA, revision=old["revision"], manifest=old["manifest"],
                 historical=old["historical"], volume_ladders=old["volume"]["ladders"],
                 extent_ladders=old["extent"]["ladders"])
    return dict(revision=meta["revision"], binaries=binaries, manifest=sha256(raw).hexdigest(),
                reset=reset, counts=count, waves=waves, width_contrasts=widths, **groups,
                failed=failed, passed=not failed)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("rows", type=Path)
    try:
        result = review(cli.parse_args().rows)
        print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
        sys.exit(int(not result["passed"]))
    except (OSError, KeyError, TypeError, IndexError, AttributeError, ArithmeticError,
            ValueError, StopIteration) as error:
        cli.exit(2, f"invalid live wave archive: {error}\n")
