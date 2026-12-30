#!/usr/bin/env python3
"""Check already downloaded REANA receipts and reduce the K08 measurements."""

import hashlib
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
PHASES = ("prior", "seed", "frozen", "latch", "heat", "cap")
TESTS = {
    "rates": "tests::rates_and_feedback_match_both_physical_limits",
    "host": "tests::periodic_host_threshold_latches_without_backdating_heat",
    "limit": "tests::insufficient_gas_limits_all_transfers_and_delays_activation",
    "clock": "tests::late_time_step_respects_physical_eddington_clock",
    "growth": "tests::eddington_growth_converges_at_first_order",
    "empty": "tests::divided_empty_owners_match_serial_including_cap",
    "atomic": "tests::divided_rejection_is_collective_and_atomic",
    "exact": "divided::exact_host_mass_rounds_once_under_repartition",
}


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def receipt(key, job, size):
    raw = job["receipt"]
    lines = raw.splitlines()
    require(job["threads"] == 1 and job["cpu"] == size and job["memory"] == "4Gi", key)
    require(sha(raw) == job["receipt_sha256"], key + " receipt")
    require("4294967296" in lines and "x86_64" in lines, key + " resources")
    for name, digest in job["inputs"].items():
        require(digest + "  " + name in lines, key + " " + name)
    require(sha(job["progress"]) + "  progress" in lines, key + " progress")
    require("status 0" in lines and job["state"] == "finished", key + " status")
    return job["progress"]


def steps(key, job, count):
    size = max(1, count)
    raw = receipt(key, job, size)
    command = job["args"][-1]
    require(command.endswith(f" -n {size} ./solver" if count else "./solver serial"), key)
    workers = re.findall(r"WORKER rank=(\d+) size=(\d+) pid=(\d+) own=(\d+) copies=(\d+)", raw)
    require(sorted(int(w[0]) for w in workers) == list(range(size)), key + " rank IDs")
    require(len({w[2] for w in workers}) == size, key + " process IDs")
    require(all(int(w[1]) == size for w in workers), key + " world size")
    require(sum(int(w[3]) for w in workers) == 4096, key + " owners")
    require(size == 1 or all(int(w[4]) > 0 for w in workers), key + " copies")
    done = sorted(int(r) for r in re.findall(r"COMPLETE rank=(\d+)", raw))
    require(done == list(range(size)), key + " completion")
    rows = [s.split() for s in raw.splitlines() if s.startswith("STEP ")]
    require(tuple(s[1] for s in rows) == PHASES, key + " phases")
    result = {}
    for (_, phase, *words), host in zip(rows, (0, 0, 0.6, 1.2, 1.2, 1.2)):
        fields = dict(w.split("=", 1) for w in words)
        label = f"{key} {phase}"
        for h in ("gas", "sink"):
            require(re.fullmatch(r"[a-f0-9]{64}", fields[h]), label + " " + h)
        owners = int(fields.pop("owners"))
        numbers = {k: float(v) for k, v in fields.items() if k not in ("gas", "sink")}
        require(all(math.isfinite(x) for x in numbers.values()), label + " finite")
        require(0 <= numbers["residual"] <= 2e-11, label + " conservation")
        require(0 <= numbers["peak"] <= 0.5 + 2e-14, label + " donor fraction")
        require(numbers["host"] == host, label + " aperture")
        require(numbers["seeded"] == (0.002 if phase == "seed" else 0), label + " seed")
        active = phase in ("heat", "cap")
        for field in ("heat", "accreted", "bondi", "eddington"):
            require((numbers[field] > 0 if active else numbers[field] == 0), label + " " + field)
        if active or phase == "seed":
            require(min(size, 2) <= owners <= size, label + " affected ranks")
            require(1 <= int(fields["debits"]) <= 40, label + " donor count")
        else:
            require(owners == 0 and numbers["debits"] == 0, label + " frozen")
        if phase == "cap":
            require(abs(numbers["peak"] - 0.5) <= 2e-14, label + " cap")
        result[phase] = fields
    require(result["seed"]["gas"] == result["frozen"]["gas"] == result["latch"]["gas"], key)
    return result


def verify(data, first=False):
    runs = data["runs"]
    live = ["serial", "mpi1", "mpi2", "mpi3", "mpi4"]
    require(set(runs) == set(TESTS) | set(live), "case list")
    require(len({v["name"] for v in runs.values()}) == len(runs), "workflow IDs")
    require(len({v["image_sha256"] for v in runs.values()}) == 1, "image")
    for keys in (TESTS, live):
        require(len({tuple(sorted(runs[k]["inputs"].items())) for k in keys}) == 1, "inputs")
    for key, suffix in TESTS.items():
        name = "cosmic::stars::k08::" + suffix
        raw = receipt(key, runs[key], 1)
        require(runs[key]["args"][-1] == name and f"test {name} ... " in raw, key)
        require("test result: ok. 1 passed; 0 failed; 0 ignored;" in raw, key + " verdict")
    control = steps("serial", runs["serial"], 0)
    differences = {}
    for count, key in enumerate(live[1:], 1):
        actual = steps(key, runs[key], count)
        for phase in PHASES:
            ref, got = control[phase], actual[phase]
            require(set(ref) == set(got), key + " fields")
            if ref != got:
                differences[key, phase] = {k for k in ref if ref[k] != got[k]}
        if first:
            require(actual["seed"]["host"].startswith("0."), key + " old MPI sign")
    if first:
        require(control["seed"]["host"].startswith("-0."), "old serial sign")
        expected = {(key, "seed"): {"host", "sink"} for key in live[1:]}
        require(differences == expected, "initial failure record")
        print("First comparison failed 4 of 24 sink checks at seeding, all gas hashes matched")
        return control
    require(not differences, f"source differences {differences}")
    print("8 fresh unit controls and 5 source workflows verified, 24 paired checkpoints matched")
    for phase, row in control.items():
        print(phase, "max fraction", row["peak"], "max scaled residual", row["residual"])
    return control


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "evidence.json"
    first = json.loads((HERE / "first.json").read_text())
    previous = verify(first, first=True)
    data = json.loads(path.read_text())
    current = verify(data)
    require(previous == current, "the serial reference changed")
    for filename in ("PROTOCOL.md", "k08-gas-mpi.rs"):
        relative = "benchmarks/cosmology/k08/mpi/" + filename
        digest = hashlib.sha256((HERE / filename).read_bytes()).hexdigest()
        for archive in (first, data):
            require(archive["source_sha256"][relative] == digest, filename)
    require(not {j["name"] for j in first["runs"].values()} &
            {j["name"] for j in data["runs"].values()}, "reused workflow")
