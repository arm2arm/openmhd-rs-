"""Descriptive leave-one-out check on the two small saved stencils."""
from itertools import combinations_with_replacement
import json
import numpy as np
from numpy.linalg import norm
from compare import HERE, TOL, close, curl, derivative, design, smooth
from state import check, identities, ROWS, WIDTH


def leave_one_out(basis):
    # For prediction at i, solve for interpolation weights over j != i.
    n, p = basis.shape
    weights = np.zeros((n, n))
    worst = 0.
    for i in range(n):
        others = np.arange(n) != i
        w, _, rank, s = np.linalg.lstsq(basis[others].T, basis[i], rcond=None)
        check(rank == p and np.isfinite(w).all(), "deficient held-out fit")
        worst = max(worst, s[0]/s[-1])
        weights[i, others] = w
        close(w @ basis[others], basis[i], "polynomial reproduction")
    check(np.count_nonzero(weights.diagonal()) == 0, "prediction contains its own sample")
    return weights, worst


def measure(sample, i, ids):
    rows = np.array([sample["rows"][str(j)] for j in ids])
    h = np.cbrt(rows[ids.index(i), 3])
    x = rows[:, :3] - rows[ids.index(i), :3]
    x -= WIDTH*np.rint(x/WIDTH)
    a = rows[:, 4:] / h
    q = design(x/h)
    cubics = [np.prod((x/h)[:, js], axis=1) for js in combinations_with_replacement(range(3), 3)]
    cubic = np.column_stack([q, *cubics])
    check(cubic.shape == (len(ids), 20), "incomplete cubic")
    g = derivative(q, -3)[0] - derivative(q, -0.25)[0]
    op = curl(g)
    gap = op @ a.ravel()
    check(norm(gap) > TOL, "no gap")
    block_power = (op.reshape(3, len(ids), 3)**2).sum(axis=(0, 2))
    result = {}
    for degree, basis in (("quadratic", q), ("cubic", cubic)):
        pred, condition = leave_one_out(basis)
        error = pred - np.eye(len(ids))
        held = np.einsum("ij,jk->ik", pred, a, optimize=False)
        check(np.isfinite(held).all(), "nonfinite prediction")
        estimate = op @ held.ravel()
        metrics = {}
        for name, weight in (("all", np.ones(len(ids))), ("curl", block_power)):
            w = weight/weight.sum()
            metrics[name] = dict(rms=np.sqrt(w @ ((held-a)**2).sum(axis=1)/3),
                                 white=np.sqrt(w @ (error**2).sum(axis=1)))
        result[degree] = dict(condition=condition, metrics=metrics,
                              gap_fraction=estimate @ gap / (gap @ gap),
                              gap_error=norm(estimate-gap)/norm(gap))
        if degree == "cubic":
            # Use precisely the same waves and phase pairs as the primary controls.
            err_op = np.einsum("ijk,jl->ilk", op.reshape(3, len(ids), 3),
                               error, optimize=False).reshape(3, -1)
            check(np.isfinite(err_op).all(), "nonfinite response")
            close(err_op @ a.ravel(), estimate-gap, "prediction operator mismatch")
            controls = [row for row in smooth(x, h, {"D": op}) if row["kind"] == "transverse"]
            errors = [row for row in smooth(x, h, {"D": err_op}) if row["kind"] == "transverse"]
            result["periodic_relative_error"] = {
                c["m"]: e["rms"]["D"]/c["rms"]["D"] for c, e in zip(controls, errors)
            }
    result["cubic_over_quadratic"] = {
        label: {k: result["cubic"]["metrics"][label][k]/result["quadratic"]["metrics"][label][k]
                for k in ("rms", "white")} for label in ("all", "curl")
    }
    return result


if __name__ == "__main__":
    rings, _ = identities()
    sample = json.loads((HERE/"sample.json").read_text())
    out = {i: measure(sample, i, rings[0, i][0]) for i in ROWS}
    print(json.dumps(out, indent=1, allow_nan=False))
