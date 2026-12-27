#!/usr/bin/env python3
"""Compare the two archived feedback pairs at the same 101 epochs."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE))
import film_record
import summary
sys.path.pop(0)

CASES = ("thermal", "kinetic")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def pair(root):
    result = [summary.verify(root / "rows" / (case + ".tsv"), root) for case in CASES]
    thermal, kinetic = result
    if thermal[0] != kinetic[0] or thermal[-1]["credited_J"] != 0 or kinetic[-1]["events"] <= 0:
        raise ValueError(f"{root}: unmatched start or feedback settings")
    return result


def checked():
    original = pair(BASE)
    fine = pair(HERE)
    proof = json.loads((HERE / "evidence.json").read_text())
    if digest(HERE / "run.sh") != proof["workflow_driver_sha256"]:
        raise ValueError("the workflow driver changed")
    for case, rows in zip(CASES, fine):
        ref = proof["cases"][case]
        if (ref["exit"] != 0 or rows[0]["cells"] != proof["initial"]["gas"]
                or rows[0]["sha256"] != proof["initial"]["first_frame"]
                or digest(HERE / ref["frame_index"]) != ref["rows_sha256"]):
            raise ValueError(f"{case}: changed measurements or initial state")
        record = HERE / "movie_rows" / (case + ".jsonl")
        if digest(record) != ref["light_sha256"]:
            raise ValueError(f"{case}: changed light or snapshot record")
        samples = [json.loads(line) for line in record.read_text().splitlines()]
        if len(samples) != len(rows):
            raise ValueError(f"{case}: incomplete sequence")
        states = "".join(f'{sample["checkpoint"]}  frames/snapshots/{i:04d}.bin\n'
                         for i, sample in enumerate(samples))
        if (sha256(states.encode()).hexdigest() != ref["snapshots_sha256"]
                or samples[-1]["checkpoint"] != ref["restart_sha256"]):
            raise ValueError(f"{case}: changed checkpoint manifest")
        for sample, row in zip(samples, rows):
            if (sample["case"] != case or sample["index"] != row["frame"]
                    or sample["time_gyr"] != row["gyr"] or sample["gas_cells"] != row["cells"]):
                raise ValueError(f"{case}: unmatched light and gas")
    return original + fine


def first_kick(rows):
    if any(b["events"] < a["events"] for a, b in zip(rows, rows[1:])):
        raise ValueError("the cumulative kick count fell")
    return next((int(r["frame"]) for r in rows if r["events"]), None)


def full(runs):
    values = [summary.measures(data) for data in runs]
    for v, data in zip(values, runs):
        i = first_kick(data)
        v["First nonzero kick count in a saved state (Myr)"] = str(5*i) if i else "none"
        # Both kinetic runs first show kicks at 60 Myr. Use only samples
        # through 55 Myr, excluding the entire interval with the first event.
        if i is not None and i != 12:
            raise ValueError("the common pre-kick interval changed")
        v["Share of outward transport through 55 Myr"] = (
            f'{summary.average(data[:12], "out") * 55 / (summary.average(data, "out") * 500):.1%}')
        v["Out on both sides, 100–500 Myr"] = f'{summary.average(data[20:], "out"):.4f}'
        v["In on both sides, 100–500 Myr"] = f'{summary.average(data[20:], "in"):.4f}'
    print("| Quantity | 1× thermal | 1× kicks | 5× thermal | 5× kicks |")
    print("|---|---:|---:|---:|---:|")
    for label in values[0]:
        print(f"| {label} | " + " | ".join(v[label] for v in values) + " |")


def intervals(runs):
    print("| Myr | 1× thermal | 1× kicks | 5× thermal | 5× kicks |")
    print("|---|---:|---:|---:|---:|")
    for i in range(0, 100, 20):
        # Shared boundary samples carry half a weight in each adjacent interval.
        rates = [summary.average(r[i:i + 21], "out") for r in runs]
        print(f"| {5*i}–{5*i+100} | " + " | ".join(f"{r:.4f}" for r in rates) + " |")


if __name__ == "__main__":
    runs = checked()
    if sys.argv[1:] == ["light"]:
        film_record.table(HERE / "movie_rows", HERE)
    elif sys.argv[1:] == ["intervals"]:
        intervals(runs)
    elif len(sys.argv) == 1:
        full(runs)
    else:
        raise SystemExit("usage: report.py [intervals|light]")
