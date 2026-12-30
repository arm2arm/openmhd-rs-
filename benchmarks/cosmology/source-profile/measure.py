"""Offline replay of a rank-local profile with physical and protocol checks."""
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
from audit import audit, compare_tables, require, sha, verify_receipt
import sample


def controls():
    runs = json.loads((RECORDS / "controls.json").read_bytes())
    tests = ["one_peer_excludes_self_and_tracks_nested_calls",
             "three_peers_count_remote_words_once_per_recipient",
             "rejected_message_and_unwinding_restore_scope"]
    require(len(runs) == len(tests), "control count")
    others = json.loads((RECORDS / "parallel.json").read_bytes())
    name = "prs30dc2f5c04list-inventory"
    inventory = others.pop(name)
    listing = verify_receipt(inventory, "dc2f5c04a", "om26-" + name + ".1",
                             ["timeout", "420", "./solver", "--list"], 1, "3Gi")
    available = set(re.findall(r"^([\w:]+): test$", listing, flags=re.MULTILINE))
    require(len(available) == 34 and len(others) == 31, "parallel inventory")
    for k, r in {**runs, **others}.items():
        require(r["inputs"]["solver"] == inventory["inputs"]["solver"], "test binary")
        test = r["args"][-2]
        require(test in available, "duplicate or unknown control")
        available.remove(test)
        out = verify_receipt(r, "dc2f5c04a", "om26-" + k + ".1",
                             ["timeout", "420", "./solver", "--exact", test, "--nocapture"], 1, "3Gi")
        require(test in out and "test result: ok. 1 passed; 0 failed" in out, "parallel test")
    require(not available, "missing library tests")
    for i, t in enumerate(tests):
        k = f"pr30dc2f5c04-c{i}"
        name = "peers::profile::tests::" + t
        text = verify_receipt(runs[k], "dc2f5c04a", "om26-" + k + ".1",
                              ["timeout", "420", "./solver", "--exact", name, "--nocapture"], 1, "3Gi")
        require(f"test {name} ... " in text and "test result: ok. 1 passed; 0 failed" in text, k)


def files(key, r, *, folder=RECORDS, source="2e17f6fb4", group="rp302e17f6fb", threads=1,
          counted=False):
    ranks = int(key[-1])
    text = verify_receipt(r, source, f"om26-{group}{key}-box.1",
                          ["timeout", "900", "python3", "-B", "sample.py", key],
                          ranks * threads, "8Gi", threads=threads)
    launcher = (HERE / "sample.py").read_bytes()
    command = sample.command(key)
    if counted:
        require(launcher.count(b'"--mpi-profile"') == 1, "profile switch")
        launcher = launcher.replace(b'"--mpi-profile"', b'"--mpi-profile-counted"')
        command[command.index("--mpi-profile")] = "--mpi-profile-counted"
    require("COMMAND " + json.dumps(command) in text, "unexpected solver arguments")
    require(text.splitlines()[-1] == "verified " + key, "incomplete run")
    require(r["inputs"]["sample.py"] == sha(launcher) and
            r["inputs"]["case.py"] == sha((PREVIOUS / "case.py").read_bytes()), "launcher")
    pids = re.findall(rf"SOURCE rank=(\d+) size={ranks} pid=(\d+)", text)
    require(sorted(int(i) for i, _ in pids) == list(range(ranks)) and
            len({pid for _, pid in pids}) == ranks, "MPI process set")
    if key == "resume3":
        seed = sha((PREVIOUS / "evidence/seed2.xz").read_bytes())
        require(r["inputs"]["previous.xz"] == seed and f"INPUT {seed}" in text, "seed checkpoint")
    archive = (folder / (key + ".xz")).read_bytes()
    require(f"OUTPUT {sha(archive)} {len(archive)}" in text, "archive")
    digests = json.loads(next(s[6:] for s in text.splitlines() if s.startswith("FILES ")))
    require(digests["a-0.010101.bin"] == digests["restart.bin"], "snapshot")
    data = case.unpack(archive)
    require(set(data) == {k for k in digests if k.endswith(".tsv") or k == "restart.bin"}, "files")
    require(all(sha(b) == digests[k] for k, b in data.items()), "archive file hashes")
    return data


def profile(key, out, *, all_phases=False):
    if key == "plain3":
        require("MPI_PHASE" not in out and "MPI_PEAK" not in out, "unexpected profiling")
        return {}
    n = int(key[-1])
    expected = set(range(n))
    count = 1 if key == "resume3" else 2
    phases = {}
    peaks = {}
    for line in out.splitlines():
        if line.startswith("MPI_PEAK "):
            rank, rss = map(int, line.split()[1:])
            require(rank not in peaks and rss >= 0, "RSS sample")
            peaks[rank] = rss
        if not line.startswith("MPI_PHASE "):
            continue
        row = line.split(maxsplit=9)
        rank, inv, ns, calls, comm, tx, rx, red = map(int, row[1:9])
        phase = row[9]
        seen = phases.setdefault(phase, {})
        require(rank in expected and rank not in seen and inv >= 1, "rank or calls")
        require(ns >= comm >= 0 and min(calls, tx, rx, red) >= 0, "timings or counts")
        require(n > 1 or tx == rx == 0, "self traffic")
        seen[rank] = dict(invocations=inv, ns=ns, calls=calls, comm=comm, sent=tx, received=rx, reduced=red)
    require(set(peaks) == expected, "rank memory samples")
    compare = {"all": 1, "trial mesh": count, "orbit and gas": count, "particle blocks": count,
               "gas": count, "source step": count, "source cells": count, "route births": count,
               "sink transfer": count, "mass refresh": count, "save checkpoint": count + 1}
    if key == "resume3":
        compare["load checkpoint"] = 1
    else:
        require("load checkpoint" not in phases, "unexpected reader")
    require(compare.keys() <= phases.keys(), key + " required phases")
    table = {}
    for label, rows in phases.items():
        reps = compare.get(label, rows.get(0, {}).get("invocations"))
        require(set(rows) == expected and all(v["invocations"] == reps for v in rows.values()),
                key + " " + label + " missing phases")
        def column(field):
            return [r[field] for r in rows.values()]
        sent, received = sum(column("sent")), sum(column("received"))
        require(sent == received, key + " " + label + " unbalanced payload")
        if not all_phases and label not in compare:
            continue
        table[label] = dict(invocations=reps, sent_bytes=sent * 8, max_sent_bytes=max(column("sent")) * 8,
                            reduction_input_bytes=sum(column("reduced")) * 8,
                            max_ns=max(column("ns")), min_ns=min(column("ns")),
                            max_peer_ns=max(column("comm")), max_calls=max(column("calls")))
    require(n == 1 or table["all"]["sent_bytes"] > 0, "missing remote transfers")
    return dict(phases=table, peak_bytes=max(peaks.values()), unavailable=sum(v == 0 for v in peaks.values()))


def report():
    controls()
    runs = json.loads((RECORDS / "runs.json").read_bytes())
    require(set(runs) == sample.CASES, "MPI cases")
    for k in ("solver", "mpi.tar"):
        require(len({v["inputs"][k] for v in runs.values()}) == 1, "different " + k)
    previous = case.unpack((PREVIOUS / "evidence/direct3.xz").read_bytes())
    expected_clocks = json.loads((PREVIOUS / "results.json").read_bytes())["clocks"]

    def decode(data, ranks):
        return audit(data, ranks, 4096, 1.e-12, 0.01, 0.010101, sink=True, dense=True,
                     particle_eta=float(case.ETA))

    expected, sources, holes, births = decode(previous, 3)
    payloads = {k: files(k, v) for k, v in runs.items()}
    for path in payloads["plain3"]:
        if path != "history.tsv":
            require(payloads["plain3"][path] == payloads["profile3"][path], path + " changed by profiling")
    summary = {}
    max_errors = {}
    for k, data in payloads.items():
        result, table, sinks, stars = decode(data, int(k[-1]))
        require(result["hashes"] == expected["hashes"] and result["steps"] == 2, k + " materials")
        require(sinks == holes and stars == births, k + " source identities")
        start = 1 if k == "resume3" else 0
        require(clock(runs[k], [1, 2][start:]) == expected_clocks[start:], k + " clock")
        max_errors[k] = compare_tables(sources, table)
        summary[k] = profile(k, runs[k]["progress"])
    return dict(stars=len(births), material_sha256=expected["hashes"],
                max_relative_source=max_errors, cases=summary)


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True, allow_nan=False))
