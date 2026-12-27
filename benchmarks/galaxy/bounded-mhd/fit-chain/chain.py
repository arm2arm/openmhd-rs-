"""Chain complete, digest-bound constraint and reduced QR witnesses for one support."""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
import itertools
from pathlib import Path
from types import ModuleType


PROOF_SHA256 = "af6e5db535432f6dbb489872714806676cb1dd0a8db5704370837ff341e69307"


def _proof_module():
    # Import the exact reviewed bytes, bypassing search paths and bytecode caches.
    path = Path(__file__).resolve().parents[1] / "fit-proof" / "qr_proof.py"
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != PROOF_SHA256:
        raise ValueError("qr_proof.digest")
    module = ModuleType("bounded_qr_proof")
    module.__file__ = str(path)
    exec(compile(raw, str(path), "exec"), vars(module))
    return module


qr = _proof_module()
Rejected = qr.Rejected


def _need(ok, label):
    if not ok:
        raise Rejected(label)


def retained_indices(rows):
    """Keep the first original rows that increase the exact rational rank."""
    pivots = []
    keep = []
    width = None
    for i, original in enumerate(rows):
        if width is None:
            width = len(original)
        _need(len(original) == width and all(type(x) in (int, Fraction) for x in original),
              "design.rows")
        row = list(map(Fraction, original))
        for k, basis in pivots:
            a = row[k]
            if a:
                row = [x - a * y for x, y in zip(row, basis, strict=True)]
        if any(row):
            k = next(j for j, x in enumerate(row) if x)
            pivots.append((k, [x / row[k] for x in row]))
            keep.append(i)
    return tuple(keep)


@dataclass(frozen=True)
class Wire:
    """Original Rust bytes and a digest supplied independently by the caller."""

    raw: bytes
    expected_sha256: str

    def verified(self, kind):
        _need(type(self.raw) is bytes and sha256(self.raw).hexdigest() == self.expected_sha256,
              kind + ".digest")
        return self.raw


@dataclass(frozen=True)
class Design:
    """Retained exact L rows, exact observation rows and completion identities."""

    retained: tuple[int, ...]
    L: tuple[tuple, ...]
    M: tuple[tuple, ...]
    W_squared: tuple
    ids: tuple[int, ...]
    components: int

    def check(self):
        _need(type(self.components) is int and self.components in (1, 3), "design.components")
        _need(self.M and self.M[0], "design.empty")
        p = len(self.M[0])
        d = p - len(self.L)
        _need(0 < d <= p <= 30, "design.space")
        _need(len(self.retained) == len(self.L)
              and all(type(i) is int and i >= 0 for i in self.retained)
              and list(self.retained) == sorted(set(self.retained)), "design.retained")
        _need(all(type(i) is int for i in self.ids) and tuple(self.ids) == tuple(range(d)),
              "design.ids")
        _need(d + 2 * self.components <= len(self.M) <= 256 * self.components
              and len(self.M) % self.components == 0, "design.surplus")
        _need(len(self.W_squared) == len(self.M)
              and all(type(w) in (int, Fraction) and w > 0 for w in self.W_squared),
              "design.weights")
        # Rank of M restricted to ker L is rank([L; M]) minus rank(L).
        pivots = retained_indices(itertools.chain(self.L, self.M))
        _need(pivots[:len(self.L)] == tuple(range(len(self.L))), "design.dependent")
        _need(len(pivots) == p, "design.rank")


def _factor(wire, kind, ids, columns):
    _need(type(wire) is Wire, kind + ".missing")
    raw = wire.verified(kind)
    try:
        return qr.package(raw, kind, ids, columns)
    except Rejected as exc:
        raise Rejected(kind + "." + str(exc)) from exc


def _basis(design, constraint):
    """Return columns of the sign-canonical Z with the entire submitted width."""
    p = len(design.M[0])
    if constraint is None:
        return [[qr.Certified.exact(int(i == j)) for i in range(p)] for j in design.ids]
    proof, z = constraint["proof"], constraint["Z"]
    return [[qr.Certified(z[i][j], *map(Decimal, proof[f"Z.{i}.{j}"]))
             for i in range(p)] for j in design.ids]


def _finish(design, constraint, reduced):
    """Common continuation from the submitted constraint factor, also used by controls."""
    if constraint is not None and constraint["verdict"] != "admissible":
        _need(reduced is None, "reduced.after-rejection")
        return dict(constraint=constraint, verdict=constraint["verdict"])

    basis = _basis(design, constraint)
    one = qr.Certified.exact(1)
    columns = [[] for _ in basis]
    for row, s in zip(design.M, design.W_squared, strict=True):
        # Form 1/s exactly before conversion. Reordering the binary64 roots
        # or rounding the observation matrix first can change the pivot scores.
        t = qr.Certified.exact(Fraction(1) / s)
        weight = (one / t.root()).root()
        entries = [qr.Certified.exact(x) for x in row]
        for column, z in zip(columns, basis, strict=True):
            column.append(weight * qr.dot(entries, z))
    fit = _factor(reduced, "reduced", design.ids, columns)
    return dict(constraint=constraint, fit=fit, verdict=fit["verdict"])


def package(design: Design, constraint: Wire | None, reduced: Wire | None) -> dict:
    """Return the trial audit for an independently selected, full-rank support."""
    design.check()
    factor = None
    if design.retained:
        factor = _factor(constraint, "constraints", design.retained, design.L)
    else:
        _need(constraint is None, "constraints.unexpected")
    return _finish(design, factor, reduced)
