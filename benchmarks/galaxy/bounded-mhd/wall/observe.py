"""Measure one immutable request with a pinned wall-measure executable on REANA."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess


def require(test, label):
    if not test:
        raise ValueError(label)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def bits(token):
    number = float.fromhex(token)
    require(math.isfinite(number), token)
    return struct.pack(">d", number).hex()


def wire(q):
    """Only physical inputs, immutable owner view and iteration limits."""
    fields = ("rho", "p", "velocity", "field", "gamma", "mu0", "wall", "face",
              "origin", "area", "time", "dt", "weight", "cold_fraction", "metal_fraction")
    require(set(q) == set(fields) | {"profile", "cell_id", "epochs", "patch", "expected",
                                    "normal", "max_expansions", "max_bisections"}, "request schema")
    require(set(q["expected"]) == {"epochs", "patch"}, "owner schema")
    tokens = [q["profile"]]
    for view in (q["expected"], q):
        require(len(view["epochs"]) == 3 and all(type(e) is int for e in view["epochs"]), "epochs")
        tokens.extend([q["cell_id"], *map(str, view["epochs"]), view["patch"]])
    for key in ("normal", *fields):
        if key in ("normal", "velocity", "field", "wall", "face", "origin"):
            require(type(q[key]) is list and len(q[key]) == 3, key)
            tokens.extend(map(bits, q[key]))
        else:
            tokens.append(bits(q[key]))
    tokens.extend(str(q[k]) for k in ("max_expansions", "max_bisections"))
    require(all(t and len(t.split()) == 1 and t == t.strip() for t in tokens), "empty token")
    return (" ".join(tokens) + "\n").encode("ascii")


def measure(executable, binary_sha256, packet_bytes, input_sha256, output):
    packet = json.loads(packet_bytes)
    require(set(packet) == {"input_sha256", "request", "case"}, "packet schema")
    require(encode(packet) == packet_bytes.rstrip(b"\n"), "noncanonical packet")
    require(sha(encode(packet["request"])) == packet["input_sha256"] == input_sha256, "request pin")
    require(sha(executable.read_bytes()) == binary_sha256, "binary pin")
    raw = wire(packet["request"])
    output.mkdir(exist_ok=False)
    (output / "request.json").write_bytes(packet_bytes)
    (output / "wire").write_bytes(raw)
    run = subprocess.run([executable.resolve()], cwd=output, input=raw, capture_output=True)
    (output / "raw").write_bytes(run.stdout)
    (output / "stderr").write_bytes(run.stderr)
    run.check_returncode()
    require(not run.stderr and sha(executable.read_bytes()) == binary_sha256, "binary changed or stderr")
    observation = {}
    for line in run.stdout.decode("ascii").splitlines():
        key, value = line.split(" ", 1)
        *parents, field = key.split(".")
        require(parents and parents[0] in {"solution", "rejection", "raw", "probe", "states"}, key)
        node = observation
        for parent in parents:
            node = node.setdefault(parent, {})
        require(field not in node, key)
        node[field] = json.loads(value)
    states = observation.pop("states", None)
    if "raw" in observation:
        require(states and set(states) == {"hll", "hlld", "signal"}
                and all(len(v) == 8 for v in states.values()), "missing mirror vectors")
    else:
        require(states is None, "unexpected mirrors")
    (output / "states.json").write_bytes(encode(states) + b"\n")
    require(("solution" in observation) != ("rejection" in observation), "ambiguous result")
    for group in ("state", "ledgers"):
        before, after = [(output / (group + "_" + phase)).read_bytes() for phase in ("before", "after")]
        require(bool(before) and bool(after), group)
        if "rejection" in observation:
            observation["rejection"][group + "_before"] = sha(before)
            observation["rejection"][group + "_after"] = sha(after)
        elif group == "ledgers":
            require(before == bytes(16) and len(after) == 128, "missing ledger entries")
            for i, side in enumerate(("gas", "support")):
                entry = observation["solution"][side]
                blob = struct.pack("<Q7d", 1, *entry["impulse"], *entry["torque"], entry["work"])
                require(after[i * 64:(i + 1) * 64] == blob, side)
        else:
            require(before == after, "a face proposal changed the primitive")
    row = dict(schema="openmhd-b-wall-v1", case=packet["case"],
               binary_sha256=binary_sha256, input_sha256=input_sha256)
    for name in ("probe", "raw", "solution", "rejection"):
        row[name] = observation.get(name)
    (output / "candidate.json").write_bytes(encode(row) + b"\n")
    for path in sorted(output.iterdir()):
        print(sha(path.read_bytes()), " " + path.name)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("binary", type=Path)
    cli.add_argument("binary_sha256")
    cli.add_argument("packet", type=Path)
    cli.add_argument("input_sha256")
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    measure(args.binary, args.binary_sha256, args.packet.read_bytes(), args.input_sha256, args.output)
