"""Independent wind budget, physical record, clock, rank and restart comparison."""
from math import fsum
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
RECORDS = HERE / "evidence"
PREVIOUS = HERE.parent / "particle-blocks/driver"
sys.path.insert(0, str(PREVIOUS))
import case
from compare import clock
from audit import MATTER, audit, check, compare_tables, require, rows, sha, verify_receipt
import wind

# Mass unit in kg. Compute energy per kg of locked stellar mass from
# the unmodified ionized EOS, before the thermal/kinetic split.
MASS = 1.3271244e30 / 6.67430e-11 / 0.678
EPSILON = (0.1 / 0.9) * 1.380649e-23 * 1e8 * (2 * 0.76 + 0.75 * 0.24) / ((5/3 - 1) * 1.67262192595e-27)


def controls():
    # One independent process per test. Pin all names, including the two
    # wind tests that deliberately provoke a failure and retry.
    matrix = {
        "66ef831b": [
            ("match", "src/cosmic/stars/wind_mpi/tests.rs", "cosmic::stars::wind_mpi::tests::", 4),
            ("exact", "src/cosmic/stars/k08/divided.rs", "cosmic::stars::k08::divided::", 1),
            ("old", "tests/wind.rs", "", 11),
        ],
        "8a1b9418": [
            ("pages", "src/cosmic/stars/checkpoint/divided/pages.rs",
             "cosmic::stars::checkpoint::divided::pages::tests::", 2),
            ("credits", "tests/cosmic_source_restart/winds.rs", "winds::", 4),
            ("threads", "tests/cosmic_stars/threads.rs", "threads::", 2),
            ("stars", "tests/cosmic_stars.rs", "", 10),
            ("joint", "tests/cosmic_source_restart/particles.rs", "particles::", 3),
            ("restart", "tests/cosmic_source_restart.rs", "", 4),
            ("holes", "tests/cosmic_holes.rs", "", 6),
            ("blocks", "tests/cosmic_blocks.rs", "", 3),
            ("collective", "tests/cosmic_collective.rs", "", 2),
        ],
    }
    return control_set(RECORDS, "wind30", matrix)


def control_set(records, series, matrix):
    runs = json.loads((records / "controls.json").read_bytes())
    source = HERE.parents[2] / "crates/galaxy-sim"
    seen = set()
    for version, sections in matrix.items():
        for group, path, prefix, count in sections:
            tests = re.findall(r"#\[test\]\s*fn (\w+)\(", (source / path).read_text())
            require(len(tests) == count, "test count " + path)
            for i, t in enumerate(tests):
                tag = series + version + group + "-c" + str(i)
                seen.add(tag)
                name = prefix + t
                cmd = ["timeout", "420", "./solver", "--exact", name, "--nocapture"]
                cpus = 4 if group == "threads" else 1
                text = verify_receipt(runs[tag], version, "om26-" + tag + ".1", cmd, cpus, "3Gi")
                require("test " + name + " ... " in text and "test result: ok. 1 passed; 0 failed" in text, tag)
    require(set(runs) == seen, "control set")
    return len(seen)


def receipts(records=RECORDS, version="8a1b9418f", series="wm30", archives=None):
    def archive(case_key):
        if archives is not None:
            return archives[case_key]
        return (records / (case_key + ".xz")).read_bytes()

    runs = json.loads((records / "runs.json").read_bytes())
    require(set(runs) == wind.CASES, "MPI cases")
    for item in ("solver", "mpi.tar", "case.py", "wind.py"):
        require(len({r["inputs"][item] for r in runs.values()}) == 1, "changed " + item)
    files = {}
    for key, entry in runs.items():
        n = int(key[-1])
        threads = 2 if key == "resume3" else 1
        args = ["timeout", "900", "python3", "-B", "wind.py", key]
        text = verify_receipt(entry, version, "om26-" + series + version[:8] + key + "-box.1", args,
                              threads * n, "8Gi", threads=threads)
        for script in [HERE / "wind.py", PREVIOUS / "case.py"]:
            require(entry["inputs"][script.name] == sha(script.read_bytes()), "launcher digest")
        require("COMMAND " + json.dumps(wind.command(key)) in text, "unexpected args")
        require(text.splitlines()[-1] == "verified " + key, "incomplete workflow")
        if key in wind.READS:
            seed = sha(archive("seed2"))
            require(entry["inputs"]["previous.xz"] == seed and f"INPUT {seed}" in text, "restart source")
        if key not in wind.WRITES:
            require("different distributed checkpoint settings" in text and
                    f"REFUSED {key} unchanged" in text and "OUTPUT " not in text, "expected refusal")
            continue
        pids = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
        require(sorted(int(i) for i, _ in pids) == list(range(n)) and
                len({pid for _, pid in pids}) == n, "MPI process set")
        for label, value in [("TEAM", threads), ("BALANCE", "Counted")]:
            found = re.findall(rf"^MPI_{label} (\d+) (\w+)$", text, re.MULTILINE)
            require(sorted(found) == [(str(i), str(value)) for i in range(n)], key + label)
        blob = archive(key)
        require(f"OUTPUT {sha(blob)} {len(blob)}" in text, "archive digest")
        digests = json.loads(next(s[6:] for s in text.splitlines() if s.startswith("FILES ")))
        end = "0.0101" if key == "seed2" else "0.010101"
        require(digests["restart.bin"] == digests[f"a-{end}.bin"], "snapshot")
        data = wind.unpack(blob)
        require(set(data) == {k for k in digests if k.endswith(".tsv") or k == "restart.bin"}, "files")
        require(all(sha(b) == digests[k] for k, b in data.items()), "raw files")
        files[key] = data
    return files, runs


def traffic(entry, ranks, steps, require_offers):
    phases = {}
    for line in entry["progress"].splitlines():
        if line.startswith("MPI_PHASE "):
            parts = line.split(maxsplit=9)
            rank, count, elapsed, calls, peer, tx, rx, reductions = map(int, parts[1:9])
            require(elapsed >= peer >= 0 and min(calls, tx, rx, reductions) >= 0, "phase counts")
            records = phases.setdefault(parts[-1], {})
            require(rank not in records, "duplicate phase")
            records[rank] = (count, tx, rx)
    for label, records in phases.items():
        require(set(records) == set(range(ranks)), label + " ranks")
        require(sum(tx - rx for _, tx, rx in records.values()) == 0, label + " imbalance")
    pairs = phases["wind pairs"]
    require(all(v[0] == steps for v in pairs.values()), "wind updates")
    offers = set(row[0] for row in phases.get("wind offers", {}).values())
    require(len(offers) <= 1 and (not offers or min(offers) > 0), "round count")
    require(bool(offers) == require_offers, "unexpected or missing wind offers")
    return dict(sent_bytes=sum(tx for _, tx, _ in pairs.values()) * 8, rounds=next(iter(offers), 0))


def ledger(data, state, sources, loading, cells=4096):
    events, earned, pending, spent, mass, last, cumulative = state["wind"]
    history = rows(data["winds.tsv"])
    require(len(history) == len(sources) == state["steps"], "wind history length")
    require((events, earned, pending, spent, mass, cumulative) ==
            tuple(history[-1][k] for k in "events earned_J pending_J spent_J launched_kg scaled_wind".split()),
            "wind header vs table")
    errors = []
    work = []
    previous = previous_mass = 0.
    count = 0
    for s, w in zip(sources, history, strict=True):
        require((w["step"], w["a"], w["fraction"], w["loading"]) ==
                (s["step"], s["a"], 0.25, loading), "wind controls")
        require(count <= w["events"] <= count + cells // 2 and w["events"].is_integer(), "number of kicks")
        require(w["pending_J"] >= 0. and w["spent_J"] >= previous and
                w["launched_kg"] >= previous_mass, "negative reserve or decreasing debit")
        require((w["events"] > count) == (w["spent_J"] > previous) ==
                (w["launched_kg"] > previous_mass), "inconsistent launch increments")
        count, previous_mass = w["events"], w["launched_kg"]
        full = EPSILON * MASS * s["expected"]
        errors.extend([
            check(w["earned_J"], 0.25 * full, "kinetic share"),
            check(s["supernovae"] * MASS * 1e6, 0.75 * full, "thermal share"),
            check(w["pending_J"] + w["spent_J"], w["earned_J"], "wind budget"),
            check(w["launched_kg"] * 0.25 * EPSILON / loading, w["spent_J"], "pair costs"),
        ])
        work.append(w["a"]**2 * (w["spent_J"] - previous) / (MASS * 1e6))
        previous = w["spent_J"]
        errors.append(check(w["scaled_wind"], fsum(work), "scaled cumulative work"))
    errors.append(check(last, work[-1], "last wind work"))
    require(pending > 0 and ((events > 0 and spent > 0) if loading == 1e8 else events == spent == 0),
            "active and stored controls")
    state["max_relative_wind_error"] = max(errors)
    state["max_relative_momentum_error"] = max(
        check(x, MATTER * 0.01 * v, "canonical momentum")
        for x, v in zip(state["momentum"], [7., -3., 2.], strict=True))
    state["wind"] = dict(events=events, credited_j=earned, pending_j=pending, spent_j=spent,
                         launched_kg=mass, last_work=last, total_work=cumulative)
    return history


def report():
    return analyze(controls(), *receipts(), local_first=False)


def check_history(files, births, cells, steps, seed=None):
    for step in range(1, steps + 1):
        parents = sorted(b["parent"] for b in births if b["step"] == step)
        require(parents == list(range(cells)), f"one birth per cell at step {step}")
    samples = [int(line.split(b"\t")[1]) for line in files["history.tsv"].splitlines()]
    require(samples == ([0, 1, 2] if seed else [0, steps]), "box history samples")
    if seed is not None:
        for name, old in seed.items():
            if name.endswith(".tsv"):
                require(files[name].startswith(old), "rewritten prefix " + name)


def analyze(tests, files, runs, local_first):
    result = {}
    histories = {}
    clocks = {}
    for key, data in files.items():
        ranks = int(key[-1])
        loading = float(wind.loading(key))
        end = 0.0101 if key == "seed2" else 0.010101
        state, source, holes, births = audit(data, ranks, 4096, 1.e-12, 0.01, end, sink=True, dense=True,
                                            particle_eta=float(case.ETA), wind=(0.25, loading))
        steps = [1] if key == "seed2" else ([2] if key == "resume3" else [1, 2])
        check_history(data, births, 4096, steps[-1], files["seed2"] if key == "resume3" else None)
        clocks[key] = clock(runs[key], steps)
        require(state["steps"] == steps[-1] and state["stars"] == 4096 * state["steps"], "fixture size")
        expected = loading == 1e8 and (not local_first or ranks > 1)
        state["traffic"] = traffic(runs[key], ranks, len(steps), expected)
        w = ledger(data, state, source, loading)
        histories[key] = (source, holes, births, w)
        result[key] = state
    for old, resumed in zip(histories["seed2"], histories["resume3"], strict=True):
        require(resumed[:len(old)] == old, "restart changed previous histories")
    clocks["resume3"] = clocks["seed2"] + clocks["resume3"]
    differences = {}
    for key in ("launch2", "launch4", "resume3", "store4"):
        base = "store1" if key == "store4" else "launch1"
        require(result[key]["hashes"] == result[base]["hashes"], key + " material records")
        require(result[key]["wind"] == result[base]["wind"], key + " wind budget")
        require(clocks[key] == clocks[base], key + " bin selection")
        require(histories[key][1:] == histories[base][1:], key + " sink, births and wind")
        differences[key] = compare_tables(histories[key][0], histories[base][0])
    return dict(controls=tests, cases=result, clocks=clocks, relative_source_difference=differences,
                refused=sorted(wind.CASES - wind.WRITES))


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, indent=2, allow_nan=False))
