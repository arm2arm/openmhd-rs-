"""REANA preflight or one isolated proof control. No comparison or solver imports."""

import argparse
from base64 import b64decode
from fractions import Fraction
import hashlib
import json
import lzma
import math
from pathlib import Path
import struct
import sys

from qr_proof import Certified, Rejected, package, package_weighted


HERE = Path(__file__).resolve().parent
LITERALS = {
    "basis.json": "91d632a051089d3491399ffd9fde93097c8649f68a53781fec8b170feb63a184",
    "constraints.json": "0fdff6f1d16c0605c27fadbea2f7c2d6afcec1bcae1b8e7f578b8648b09aa2b8",
    "design.json": "c6bc09729ff71874fb4d3131669c04eea844960eb67de1a8393b29d1934523c1",
    "support.json": "5ca44df443d83df89f4b09e0a089044d5ea18180af0c508ba19a125a9937370b",
}
PRODUCERS = ("scalar_constraints", "scalar_reduced", "vector_constraints",
             "vector_reduced", "thin", "interior", "repivot")
# The tuple is fixture, mutation, required label. A passing thin control
# requires a completed rank-ratio rejection, never an admitted fit.
PLAN = {
    "scalar": ("scalar", "copy", "pass"),
    "vector": ("vector", "copy", "pass"),
    "interior": ("interior", "copy", "pass"),
    "thin": ("thin", "copy", "pass"),
    "scalar-reverse": ("scalar", "reverse", "pass"),
    "vector-reverse": ("vector", "reverse", "pass"),
    "scalar-width": ("scalar", "widen", "pass"),
    "vector-width": ("vector", "widen", "pass"),
    "missing-z": ("scalar", "drop-z", "missing:Z.0.0"),
    "missing-constraint": ("vector", "drop-constraint", "weighted.constraint"),
    "missing-reduced": ("scalar", "drop-reduced", "weighted.reduced"),
    "wrong-divisor": ("scalar", "divisor", "weighted.basis"),
    "retained-order": ("vector", "retained", "weighted.retained"),
    "duplicate-owner": ("interior", "duplicate", "weighted.owner"),
    "weight-zero": ("interior", "zero-weight", "weighted.weight"),
    "weight-rounded": ("scalar", "float-weight", "weighted.weight"),
    "weight-changed": ("interior", "change-weight", "score:size.0"),
    "owner-swapped": ("interior", "swap-owner", "score:unit.1.1"),
    "short-row": ("vector", "short", "weighted.shape"),
    "false-admission": ("thin", "admit", "verdict.native"),
    "repivot": ("repivot", "copy", "pass"),
    "repivot-sign": ("repivot", "sign", "score:R.1.2"),
    "repivot-point": ("repivot", "point", "zero:R.1.2"),
    "repivot-joint": ("repivot", "joint", "score:R.1.2"),
    "padded-grid-zero": ("padded", "copy", "pass"),
    "nonzero-grid-point": ("lost", "copy", "pass"),
}


def check(ok, label):
    if not ok:
        raise ValueError(label)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
            + "\n").encode("ascii")


def preflight():
    check(len(PLAN) == 26 and sum(v[2] == "pass" for v in PLAN.values()) == 11, "inventory")
    literals = {}
    for name, expected in LITERALS.items():
        raw = (HERE.parent / "fit" / name).read_bytes()
        check(digest(raw) == expected, name)
        literals[name] = json.loads(raw)
    # Stage the reviewed archive intact. Select by exact Rust producer and
    # retain the emitted newline. Full workflow checks remain in witness_report.
    archive = (HERE.parent / "records/serial/witness.json.xz").read_bytes()
    records = json.loads(lzma.decompress(archive))
    wires = {}
    for name in PRODUCERS:
        record = records["witness_" + name]
        wire = b64decode(record["witness.json"], validate=True)
        check(wire.endswith(b"\n") and digest(wire) + "  witness.json" in
              record["receipt"].splitlines(), name)
        wires[name] = wire
    sources = {f: digest((HERE / f).read_bytes()) for f in ("qr_proof.py", "weighted_controls.py")}
    receipt = encode(dict(schema="bounded-weighted-proof-v1", python=sys.version, controls=PLAN,
                          literals=LITERALS, sources=sources, archive_sha256=digest(archive),
                          witnesses={k: digest(v) for k, v in wires.items()}))
    return receipt, wires, literals


def fixture(case, wires, literals):
    """Reconstruct the Rust graph fixtures from independent frozen literals."""
    scalar = case == "scalar"
    components = 3 if case == "vector" else 1
    degree, divisor = (3, 3) if scalar else (2, 1)
    powers = literals["basis.json"][str(degree)]
    raw_l, keep = [], []
    prefix = 0xbf17000000000001 << 64
    if case in ("scalar", "vector"):
        key = ("phi3" if scalar else "A2") + ":xlo=-1/2,ylo=-1/2,zlo=-1/2"
        for i, (_, _, _, terms, dependency) in enumerate(literals["constraints.json"][key]["raw"]):
            row = [0] * (len(powers) * components)
            for col, value in terms:
                row[col] = divisor * Fraction(value)
            raw_l.append(row)
            if dependency is None:
                keep.append(i)
        # The original Rust corner assigns synthetic IDs by xyz mask.
        # Keep the literal table's different storage order to exercise sorting.
        points = []
        for _, vector, weight in literals["design.json"][f"unit8:{prefix + 4:032x}"]:
            x, y, z = map(int, vector)
            points.append((4*x + 2*y + z, vector, Fraction(weight)))
        check(sorted(i for i, _, _ in points) == list(range(7)), "corner masks")
        constraint, reduced = wires[case + "_constraints"], wires[case + "_reduced"]
    else:
        graph = literals["support.json"]["thin" if case == "thin" else "ring6"]
        points = [(i, graph["points"][i], None) for i in range(12)]
        constraint, reduced = None, wires[case]

    observations = []
    for owner, coordinates, weight in points:
        xyz = list(map(Fraction, coordinates))
        squared = 1 / (1 + sum(x * x for x in xyz))
        check(weight is None or weight == squared, "O1 weight")
        row = [divisor * math.prod(x**k / math.factorial(k)
                                   for x, k in zip(xyz, map(int, power), strict=True))
               for power in powers]
        observations.append([prefix + owner, row, squared])
    return dict(constraint_raw=constraint, reduced_raw=reduced, raw_l=raw_l,
                retained=keep, observations=observations, components=components,
                divisor=divisor)


def replay(case, inputs):
    if case in ("padded", "lost"):
        one = Certified.exact(inputs["one"])
        if case == "padded":
            root = one.root()
            value = -(root - root)
        else:
            value = -(one + Certified.exact(inputs["tiny"]) - one)
        return dict(score_bits=struct.pack(">d", value.score).hex(), proof=value.pair())
    if case == "repivot":
        return package(inputs["reduced_raw"], "reduced", [0, 1, 2],
                       [[-2, 0, 0, 0, 0], [-3, 4, 0, 0, 0], [0, 0, 7, 0, 0]])
    return package_weighted(**inputs)


def baseline(case, audit):
    if case in ("padded", "lost"):
        lo, hi = map(Fraction, audit["proof"])
        if case == "padded":
            check(audit["score_bits"] == "0000000000000000" and lo < 0 < hi, "grid zero")
        else:
            check(audit["score_bits"] == "8000000000000000" and lo == hi == -Fraction(1, 2**60),
                  "lost increment")
        return
    check(audit["verdict"] == ("rank-ratio" if case == "thin" else "admissible"), "verdict")
    if case == "repivot":
        check(struct.pack(">d", audit["R"][1][2]).hex() == "8000000000000000", "negative zero")
        lo, hi = map(Fraction, audit["proof"]["R.1.2"])
        check(lo < 0 < hi, "off-grid cancellation")
        return
    constraint, fit = audit["constraint"], audit["fit"]
    counts = {"scalar": (1029, 15), "vector": (2117, 92),
              "interior": (0, 317), "thin": (0, 317)}
    check((len(constraint["proof"]) if constraint else 0, len(fit["proof"])) == counts[case],
          "factor inventory")
    check(fit["verdict"] == audit["verdict"], "inner verdict")
    if case == "thin":
        lo, hi = map(Fraction, fit["rho"][-1])
        check(0 < lo <= hi < Fraction(1, 10**10) and Fraction(fit["kappa_F"][0]) > 10**8,
              "thin limits")


def mutate(op, inputs, audit):
    if op in ("sign", "point", "joint", "admit"):
        wire = json.loads(inputs["reduced_raw"])
        if op == "admit":
            wire["verdict"] = "admissible"
        else:
            cut = wire["cuts"]["R.1.2"]
            if op in ("sign", "joint"):
                cut[0] = "0000000000000000"
            if op in ("point", "joint"):
                cut[1:] = [[0, -288, [0] * 16] for _ in range(2)]
        inputs["reduced_raw"] = encode(wire)
    elif op in ("widen", "drop-z"):
        wire = json.loads(inputs["constraint_raw"])
        if op == "drop-z":
            del wire["cuts"]["Z.0.0"]
        else:
            # Widen the strongest constant coefficient in the first
            # completion column by 2^-32 without changing its score.
            z = audit["constraint"]["Z"]
            constants = (0,) if len(z) == 20 else (0, 10, 20)
            i = max(constants, key=lambda k: abs(z[k][0]))
            cut = wire["cuts"][f"Z.{i}.0"]
            sign, exponent, limbs = cut[2]
            value = sign * sum(w << (32*j) for j, w in enumerate(limbs)) + (1 << 256)
            check(value and exponent == -288 and z[i][0] != 0, "widen target")
            cut[2] = [1 if value > 0 else -1, exponent,
                      [(abs(value) >> (32*j)) & 0xffffffff for j in range(16)]]
        inputs["constraint_raw"] = encode(wire)
    elif op == "reverse":
        inputs["observations"].reverse()
    elif op == "drop-constraint":
        inputs["constraint_raw"] = None
    elif op == "drop-reduced":
        inputs["reduced_raw"] = None
    elif op == "divisor":
        inputs["divisor"] = 1
    elif op == "retained":
        inputs["retained"].reverse()
    elif op == "duplicate":
        inputs["observations"][1][0] = inputs["observations"][0][0]
    elif op == "swap-owner":
        # Equal weights and opposite x coordinates leave both first sizes
        # unchanged. The sign of the first nonzero x entry must flip.
        a, b = inputs["observations"][1:3]
        a[0], b[0] = b[0], a[0]
    elif op == "change-weight":
        inputs["observations"][0][2] = Fraction(1, 4)
    elif op in ("zero-weight", "float-weight"):
        inputs["observations"][0][2] = 0 if op == "zero-weight" else 0.5
    elif op == "short":
        inputs["observations"][1][1].pop()
    else:
        raise ValueError(op)


def verify_width(before, after):
    def widened(original, changed):
        a, b = map(Fraction, original)
        lo, hi = map(Fraction, changed)
        return lo <= a <= b <= hi and hi - lo > b - a

    old, new = before["fit"], after["fit"]
    check(encode(old["R"]) == encode(new["R"]) and old["scores"] == new["scores"],
          "width changed scores")
    for key in ("size.0", "norm.R", "norm.inv"):
        check(widened(old["proof"][key], new["proof"][key]), key)
    check(widened(old["kappa_F"], new["kappa_F"]), "kappa width")


def save_inputs(out, prefix, inputs):
    metadata = {}
    for k, v in inputs.items():
        if type(v) is bytes:
            (out / f"{prefix}-{k}.json").write_bytes(v)
            metadata[k] = digest(v)
        else:
            metadata[k] = v
    raw = json.dumps(metadata, default=str, sort_keys=True, allow_nan=False).encode("ascii")
    (out / f"{prefix}-inputs.json").write_bytes(raw)
    return raw


def control(name, wires, literals, out, pin):
    case, op, expected = PLAN[name]
    if case == "repivot":
        inputs = dict(reduced_raw=wires[case])
    elif case == "padded":
        inputs = dict(one=1)
    elif case == "lost":
        inputs = dict(one=1, tiny=Fraction(1, 2**60))
    else:
        inputs = fixture(case, wires, literals)
    original = save_inputs(out, "original", inputs)
    audit = replay(case, inputs)
    baseline(case, audit)
    (out / "audit.json").write_bytes(encode(audit))
    observed = "pass"
    if op != "copy":
        mutate(op, inputs, audit)
        check(save_inputs(out, "tested", inputs) != original, "unchanged mutation")
        try:
            changed = replay(case, inputs)
        except Rejected as exc:
            observed = str(exc)
        else:
            check(op in ("reverse", "widen"), "accepted malformed input")
            baseline(case, changed)
            if op == "reverse":
                check(encode(audit) == encode(changed), "owner order")
            else:
                verify_width(audit, changed)
            (out / "changed.json").write_bytes(encode(changed))
    check(expected == observed, f"expected {expected}, got {observed}")
    files = {f.name: digest(f.read_bytes()) for f in out.iterdir()}
    return dict(status="weighted-proof-control-only", id=name, case=case, operation=op,
                receipt_sha256=pin, expected=expected, observed=observed, files=files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("preflight", "control"):
        cmd = commands.add_parser(action)
        if action == "control":
            cmd.add_argument("name", choices=sorted(PLAN))
            cmd.add_argument("receipt", type=Path)
            cmd.add_argument("pin")
        cmd.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir()
    receipt, wires, literals = preflight()
    if args.action == "preflight":
        (args.out / "receipt.json").write_bytes(receipt)
        return
    check(args.receipt.read_bytes() == receipt and digest(receipt) == args.pin, "preflight")
    report = control(args.name, wires, literals, args.out, args.pin)
    (args.out / "report.json").write_bytes(encode(report))


if __name__ == "__main__":
    main()
