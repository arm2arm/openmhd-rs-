"""REANA entry point for one registered control using a real compiled Audit."""

import argparse
from decimal import Decimal
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path

from qr_proof import Certified, Rejected, package


HERE = Path(__file__).resolve().parent
CONTROLS = json.loads((HERE / "controls.json").read_bytes())


def _encoded(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
            + "\n").encode("ascii")


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _check(ok, label):
    if not ok:
        raise RuntimeError(label)


def _inputs(case):
    # Literal columns in the original order, independent of all witness fields.
    if case == "identity":
        return "constraints", [0, 3], [[1, 0, 0], [0, 1, 0]]
    if case == "repivot":
        return "reduced", [0, 1, 2], [[-2, 0, 0, 0, 0], [-3, 4, 0, 0, 0], [0, 0, 7, 0, 0]]
    x = {"rank_ratio": Fraction(1, 2**34), "condition": Fraction(1, 2**26),
         "unresolved": Fraction.from_float(1e-10)}[case]
    return "constraints", [0, 1], [[1, 0, 0], [1, x, 0]]


def _pair(values):
    return tuple(map(Decimal, values))


def _baseline(case, audit):
    proof = audit["proof"]
    _check(len(proof) == (44 if case == "repivot" else 26), "cut count")
    k_min, k_max = _pair(audit["kappa_F"])
    r_min, r_max = _pair(audit["rho"][-1])
    _check(r_min > 0, "positive final ratio")
    if case == "identity":
        _check(audit["verdict"] == "admissible" and audit["pivots"] == [0, 3]
               and audit["beta_signs"] == [-1, -1] and audit["null_signs"] == [1]
               and audit["R"] == [[1, 0], [0, 1]] and audit["Z"] == [[0], [0], [1]],
               "identity factor")
        for key in ("size.0", "unit.0.0", "tail.0", "R.0.0", "inv.0.0"):
            lo, hi = _pair(proof[key])
            _check(lo < 1 < hi, "missing root width at " + key)
        _check(k_min <= 2 < Decimal.from_float(math.sqrt(2) * math.sqrt(2)) <= k_max,
               "rounded condition")
    elif case == "repivot":
        _check(audit["verdict"] == "admissible" and audit["pivots"] == [0, 2, 1]
               and audit["beta_signs"] == [1, -1, 1] and audit["scales"] == [2, 5, 7],
               "repivot factor")
        lo, hi = _pair(proof["unit.1.0"])
        _check(lo <= Decimal("-0.6") <= hi < Decimal.from_float(-0.6), "unit score leaked")
        lo, hi = _pair(proof["R.2.2"])
        _check(lo <= Decimal("0.8") <= hi < Decimal.from_float(0.8), "R score leaked")
        _check(r_min <= lo and r_max >= Decimal.from_float(0.8), "rounded ratio")
    elif case == "condition":
        _check(audit["verdict"] == "condition" and r_min >= Decimal("1e-10")
               and k_min > 10**8, "condition only")
    elif case == "rank_ratio":
        _check(audit["verdict"] == "rank-ratio" and r_max < Decimal("1e-10")
               and k_min > 10**8, "rank before condition")
    else:
        _check(audit["verdict"] == "BoundaryQRDecisionUnresolved"
               and r_min < Decimal("1e-10") <= r_max and k_min > 10**8,
               "ambiguity before condition")


def _changed_width(name, audit):
    proof = audit["proof"]
    if name == "certified-input":
        lo, hi = _pair(proof["unit.0.0"])
        _check(lo < Decimal("0.981") and hi > Decimal("1.02"), "lost input width")
    elif name == "wider-size":
        widened = 1 + Fraction(1, 2**288)
        _check(Fraction(proof["size.0"][1]) == widened, "lost low limb")
        _check(Fraction(proof["R.0.0"][0]) <= 1 / widened
               and Fraction(proof["inv.0.0"][1]) >= widened, "lost size width")
    elif name == "wider-inverse":
        _check(Decimal(proof["norm.inv"][1]) > Decimal("2.2")
               and Decimal(audit["kappa_F"][1]) > Decimal("3.1"), "lost inverse width")
    else:
        raise RuntimeError("unregistered passing mutation")


def _mutate(raw, columns, operation, *values):
    if operation == "certified":
        columns[0][0] = Certified(1.0, Decimal("0.99"), Decimal("1.01"))
        return raw
    if operation == "opposite":
        columns[0][0] = -1
        return raw
    if operation == "duplicate":
        return b'{"k\\u0069nd":"constraints",' + raw.lstrip()[1:]
    obj = json.loads(raw)
    if operation == "disjoint":
        # Identical singleton endpoints at 2 in place of the first unit entry.
        for endpoint in obj["cuts"]["unit.0.0"][1:]:
            endpoint[2][9] = 2
    else:
        node = obj
        for key in operation[:-1]:
            node = node[key]
        if values:
            node[operation[-1]] = values[0]
        else:
            del node[operation[-1]]
    _check(_encoded(obj) != _encoded(json.loads(raw)), "unchanged mutation")
    return _encoded(obj)


def run(name, raw, out):
    case, expected, *change = CONTROLS[name]
    out.mkdir()
    (out / "witness.json").write_bytes(raw)
    kind, ids, columns = _inputs(case)
    baseline = package(raw, kind, ids, columns)
    _baseline(case, baseline)
    (out / "factor.json").write_bytes(_encoded(baseline))
    observed = "pass"
    if change:
        tested = _mutate(raw, columns, *change)
        _check(tested != raw or columns != _inputs(case)[2], "unchanged control")
        (out / "tested.json").write_bytes(tested)
        try:
            result = package(tested, kind, ids, columns)
        except Rejected as exc:
            observed = str(exc)
        else:
            _changed_width(name, result)
            (out / "changed-factor.json").write_bytes(_encoded(result))
    _check(observed == expected, f"expected {expected}, observed {observed}")
    files = {path.name: _digest(path.read_bytes()) for path in out.iterdir()}
    sources = {f: _digest((HERE / f).read_bytes())
               for f in ("qr_proof.py", "controls.py", "controls.json")}
    report = dict(id=name, witness="witness_" + case, status="proof-control-only",
                  expected=expected, observed=observed, verdict=baseline["verdict"],
                  files=files, sources=sources)
    (out / "report.json").write_bytes(_encoded(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("id", choices=sorted(CONTROLS))
    parser.add_argument("witness", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.id, args.witness.read_bytes(), args.out)
