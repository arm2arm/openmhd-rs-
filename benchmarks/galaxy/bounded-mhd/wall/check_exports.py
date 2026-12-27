"""One REANA audit of actual bytes, or one complete frozen CLI comparison."""

import json
from pathlib import Path
import struct
import subprocess
import sys

from exports import BINARY, HERE, require, sha, verify

REFERENCE = "96c43c45438a8eaa8eeb258f81cb674043cd0463653df927520d5cb7e7587bf5"
REDUCER = "98184299c0565aa09806f30ad1a0f8115538391c6a57da26dc5b6c6b4fc8e4c7"
MUTATIONS = {
    "small": ("rest-xp-0", "contact.fast_speed"),
    "reversed": ("rest-zm-2", "rest-zm-2.solution.waves: reversed pair"),
    "nonzero": ("rest-zm-2", "contact.zero_waves"),
    "low-fan": ("gas-xp-0", "state.cfl"),
}


def flat(q, fields):
    for key in fields.split():
        for value in q[key] if isinstance(q[key], list) else [q[key]]:
            yield float.fromhex(value)


def fixture(q, row):
    """Build the expected little-endian fixture independently from the literals."""
    state = bytearray()
    wire = [q["profile"]]
    for owner in (q["expected"], q):
        state.extend(int(q["cell_id"], 16).to_bytes(16, "little"))
        state.extend(struct.pack("<3Q", *owner["epochs"]))
        state.extend(owner["patch"].encode("ascii"))
        wire.extend([q["cell_id"], *map(str, owner["epochs"]), owner["patch"]])
    fields = "normal rho p velocity field gamma mu0 wall face origin area time dt weight cold_fraction metal_fraction"
    wire.extend(struct.pack(">d", value).hex() for value in flat(q, fields))
    wire.extend(str(q[key]) for key in ("max_expansions", "max_bisections"))
    require((" ".join(wire) + "\n").encode() == row["wire"], "wire")
    fields = "rho p gamma mu0 velocity field cold_fraction metal_fraction wall face origin area time"
    state.extend(struct.pack("<23d", *flat(q, fields)))
    state.extend(struct.pack("<d", float.fromhex(q["dt"]) * float.fromhex(q["weight"])))
    require(state == row["state_before"] == row["state_after"], "fixture")
    require(row["ledgers_before"] == bytes(16), "initial ledger")


def raw_lines(blob):
    fields = {}
    for line in blob.decode("ascii").splitlines():
        key, value = line.split(" ", 1)
        require(key not in fields, key)
        fields[key] = json.loads(value)
    return fields


def flatten(node, prefix):
    for key, value in node.items():
        name = prefix + "." + key
        if isinstance(value, dict):
            yield from flatten(value, name)
        else:
            yield name, value


def signed_pressure(u, gamma):
    require(len(u) == 8 and u[0] > 0, "mirror density")
    _, mx, my, mz, energy, bx, by, bz = u
    kinetic = (mx * mx + my * my + mz * mz) / u[0]
    magnetic = bx * bx + by * by + bz * bz
    return (gamma - 1.0) * (energy - 0.5 * (kinetic + magnetic))


def encode(fields):
    return json.dumps(fields, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def audit(rows):
    counts = dict(solutions=0, rollbacks=0, mirrors=0, fallback=0)
    negative = {k: [] for k in ("hll", "hlld", "signal")}
    for name, row in rows.items():
        q = json.loads(row["request.json"])["request"]
        fixture(q, row)
        c = json.loads(row["candidate.json"])
        decoded = raw_lines(row["raw"])
        exported = {}
        for group in ("rejection", "solution", "probe", "raw"):
            if c[group] is not None:
                exported.update(flatten(c[group], group))
        if c["rejection"] is not None:
            require(c["solution"] is None and row["ledgers_after"] == bytes(16), name)
            for key in ("state_before", "state_after", "ledgers_before", "ledgers_after"):
                require(exported.pop("rejection." + key) == sha(row[key]), name)
            counts["rollbacks"] += 1
        else:
            journal = bytearray()
            for side in ("gas", "support"):
                entry = c["solution"][side]
                journal.extend(struct.pack("<Q7d", 1, *entry["impulse"], *entry["torque"], entry["work"]))
            require(journal == row["ledgers_after"], name)
            counts["solutions"] += 1
        states = json.loads(row["states.json"])
        if c["raw"] is None:
            require(states is None, name)
        else:
            counts["mirrors"] += 1
            require(set(states) == set(negative), name)
            for key, vector in states.items():
                exported["states." + key] = vector
                p = signed_pressure(vector, float.fromhex(q["gamma"]))
                require(struct.pack("<d", p) == struct.pack("<d", c["raw"][key + "_p"]), name)
                if p < 0:
                    negative[key].append(name)
            if c["raw"]["hlld_fallback"]:
                require(struct.pack("<8d", *states["hll"]) == struct.pack("<8d", *states["hlld"]), name)
                require(c["raw"]["hlld_traction"] == c["raw"]["hll_traction"], name)
                counts["fallback"] += 1
        require(encode(decoded) == encode(exported), name + " raw output")
    require((counts["solutions"], counts["rollbacks"], counts["mirrors"]) == (180, 83, 252), "coverage")
    return dict(counts=counts, negative_pressure=negative)


def compare(control):
    source = Path("candidates.jsonl")
    if control != "complete":
        name, reason = MUTATIONS[control]
        lines = source.read_bytes().splitlines(keepends=True)
        index, = [i for i, line in enumerate(lines) if json.loads(line)["case"] == name]
        row = json.loads(lines[index])
        s = row["solution"]
        if control == "small":
            s["cfl"] = 0.125
        elif control == "low-fan":
            s["waves"][0] += 1e-13
            s["cfl"] = abs(s["waves"][0])
        else:
            s["waves"] = [1e-13, -1e-13] if control == "reversed" else [-1e-13, 1e-13]
        lines[index] = encode(row) + b"\n"
        source = Path("mutated.jsonl")
        source.write_bytes(b"".join(lines))
    require(sha(Path("reduce.py").read_bytes()) == REDUCER, "reducer pin")
    result = subprocess.run([sys.executable, "-B", "reduce.py", "check", "--references", "references.jsonl",
                             "--references-sha256", REFERENCE, "--candidates", str(source),
                             "--binary-sha256", BINARY], stdout=subprocess.PIPE)
    Path("comparison.json").write_bytes(result.stdout)
    report = json.loads(result.stdout)
    require(report["hashes"]["candidates"] == sha(source.read_bytes()), "comparison input")
    if control == "complete":
        require(result.returncode == 0 and report["passed"] and not report["failed_cases"], "comparison")
        require(report["counts"] == dict(references=252, candidates=263, positive_solutions=180,
                                         rotation=150, boost=120), "coverage")
    else:
        require(result.returncode == 1 and not report["passed"] and report["failed_cases"] == [name]
                and report["cases"][name]["failures"] == [reason], "unexpected diagnosis")
    return dict(control=control, code=result.returncode, counts=report["counts"],
                failures={n: report["cases"][n]["failures"] for n in report["failed_cases"]},
                hashes=report["hashes"])


if __name__ == "__main__":
    command, = sys.argv[1:]
    if command in ("preflight", "snapshots"):
        exports = verify(HERE)
        summary = dict(exports=len(exports)) if command == "preflight" else audit(exports)
    else:
        summary = compare(command)
    Path("result.json").write_bytes(encode(summary) + b"\n")
    print("verified", command)
