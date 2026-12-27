"""Run one registered weighted QR chain control on REANA."""

import argparse
from base64 import b64decode
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
import json
import lzma
from pathlib import Path

import chain
from inputs import assemble


HERE = Path(__file__).resolve().parent
CONTROLS = json.loads((HERE / "controls.json").read_bytes())
# Reviewed archive at 7a90b8252 and independently pinned original bytes, terminal LF included.
ARCHIVE = "7b7db8824444c1a1f0cd878db622c5d4e0395c470017c2ddc99d3dd6109bcea5"
PINS = {
    "scalar_constraints": "0b72efe64910151ee3962e44fe35d7f131d5187d7c03c196fadd8cf5f8f2509e",
    "scalar_reduced": "228c39294efe45436f9c5bceba33bc9a64433a17df93af2468ef7bf287c40ccc",
    "vector_constraints": "fbc66fe31f36c39757600d3f8dd73df312c2779dbf2334a102ca3982791f5cb3",
    "vector_reduced": "e34f9feb41edd762bb89ff91ad8450c3412de537d622d324320fb6c9ff27e5bf",
    "interior": "b95cbf886d4389bc1a4fb0a1810f77afea725bbe06b4aa7c6b6e720a372d8987",
    "thin": "3daa6d20be1dc40c7f040557ed62b5f07d41c476158b1ac0f0935d7b4ee5d32d",
}


def _check(ok, label):
    if not ok:
        raise ValueError(label)


def _save(path, obj):
    def rational(x):
        if type(x) is Fraction:
            return str(x)
        raise TypeError(type(x))

    text = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False,
                      default=rational)
    path.write_bytes((text + "\n").encode("ascii"))


def _wires(source, case, out):
    archive = None
    if not source.is_dir():
        compressed = source.read_bytes()
        _check(sha256(compressed).hexdigest() == ARCHIVE, "archive.digest")
        archive = json.loads(lzma.decompress(compressed))

    def read(name):
        if archive is None:
            raw = (source / (name + ".json")).read_bytes()
        else:
            raw = b64decode(archive["witness_" + name]["witness.json"], validate=True)
        wire = chain.Wire(raw, PINS[name])
        (out / (name + ".json")).write_bytes(wire.verified(name))
        return wire

    if case in ("scalar", "vector"):
        return read(case + "_constraints"), read(case + "_reduced")
    return None, read(case)


def _baseline(case, audit):
    constraint, fit = audit["constraint"], audit["fit"]
    cuts, reduced = {"scalar": (1029, 15), "vector": (2117, 92),
                     "thin": (0, 317), "interior": (0, 317)}[case]
    if cuts:
        _check(constraint["verdict"] == "admissible" and len(constraint["proof"]) == cuts,
               "baseline.constraints")
    else:
        _check(constraint is None, "baseline.empty")
    expected = "rank-ratio" if case == "thin" else "admissible"
    _check(len(fit["proof"]) == reduced and audit["verdict"] == fit["verdict"] == expected,
           "baseline.fit")
    if case == "thin":
        lo, hi = map(Decimal, fit["rho"][-1])
        _check(fit["pivots"] == [0, 2, 1, 7, 6, 5, 3, 9, 4, 8]
               and Decimal(fit["proof"]["R.9.9"][0]) > 0
               and 0 < lo <= hi < Decimal("1e-10") and Decimal(fit["kappa_F"][0]) > 10**8,
               "baseline.thin")


def _mutation(name, design, audit, out):
    # Mutate only after packaging authenticated bytes. The two Z probes enter
    # precisely the same continuation as the ordinary constraint result.
    if name in ("z-width", "z-score"):
        factor = deepcopy(audit["constraint"])
        for i, row in enumerate(factor["Z"]):
            if name == "z-width":
                key = f"Z.{i}.0"
                lo, hi = map(Decimal, factor["proof"][key])
                factor["proof"][key] = [str(min(lo, -2)), str(max(hi, 2))]
            else:
                row[0] = 0.0
        _check(factor != audit["constraint"], "unchanged Z")
        _save(out / "changed-constraint.json", factor)
        return lambda c, r: chain._finish(design, factor, r)

    if name == "wall-order":
        rows = list(design.L)
        rows[0], rows[1] = rows[1], rows[0]
        changed = replace(design, L=tuple(rows))
    elif name == "owner-order":
        rows = list(design.M)
        rows[1], rows[2] = rows[2], rows[1]
        changed = replace(design, M=tuple(rows))
    elif name == "thin-rounded-weight":
        weights = list(design.W_squared)
        _check(weights[5] == Fraction(2**54, 2**54 + 1), "thin weight")
        weights[5] = 1
        changed = replace(design, W_squared=tuple(weights))
    else:
        raise ValueError("unregistered mutation")
    _check(changed != design, "unchanged design")
    _save(out / "changed-design.json", vars(changed))
    return lambda c, r: chain.package(changed, c, r)


def run(name, source, out):
    case, expected = CONTROLS[name]
    out.mkdir()
    constraint, reduced = _wires(source, case, out)
    design, inputs = assemble(case)
    _save(out / "inputs.json", inputs)
    audit = chain.package(design, constraint, reduced)
    _baseline(case, audit)
    _save(out / "audit.json", audit)
    observed = "pass"
    if name != case:
        trial = _mutation(name, design, audit, out)
        try:
            trial(constraint, reduced)
        except chain.Rejected as exc:
            observed = str(exc)
        else:
            raise ValueError("accepted mutation")
    _check(observed == expected, f"expected {expected}, observed {observed}")
    files = {f.name: sha256(f.read_bytes()).hexdigest() for f in out.iterdir()}
    sources = {f: sha256((HERE / f).read_bytes()).hexdigest()
               for f in ("chain.py", "inputs.py", "graphs.json", "controls.py", "controls.json")}
    sources["../fit-proof/qr_proof.py"] = chain.PROOF_SHA256
    report = dict(id=name, case=case, expected=expected, observed=observed,
                  verdict=audit["verdict"], status="chain-control-only",
                  files=files, sources=sources)
    _save(out / "report.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", choices=sorted(CONTROLS))
    parser.add_argument("witnesses", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.id, args.witnesses, args.out)
