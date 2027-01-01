"""Two fixed 32³ stencil controls. No mesh reconstruction or evolution."""
import json
from pathlib import Path
import numpy as np
from numpy.linalg import norm, svd
from state import check, identities, ROWS, WIDTH

HERE = Path(__file__).resolve().parent
SEED = np.array([0., 0., 1.])
TOL = 1e-10


def close(got, expected, what):
    err = norm(np.asarray(got) - expected)
    check(err <= TOL * max(1., norm(expected)), what)
    return float(err)


def design(d):
    x, y, z = d.T
    return np.column_stack((np.ones(len(x)), d, d**2/2, x*y, x*z, y*z))


def derivative(q, power):
    # Three rows mapping point samples to h times gradient.
    w = (1 + (q[:, 1:4]**2).sum(axis=1))**power
    weighted = w[:, None] * q
    a, r = np.linalg.qr(weighted)
    check(min(abs(np.diag(r))) > 1e-12, "small QR diagonal")
    gradient = np.linalg.solve(r, a.T*w)[1:4]
    inv, _, rank, singular = np.linalg.lstsq(weighted, np.diag(w), rcond=None)
    check(rank == 10, "rank loss")
    residual = close(gradient, inv[1:4], "SVD disagreement")
    moments = close(gradient @ q, np.eye(10)[1:4], "quadratic reproduction")
    null = close(gradient @ np.ones(len(w)), np.zeros(3), "constant response")
    return gradient, dict(condition=singular[0]/singular[-1], qr_min=min(abs(np.diag(r))),
                          svd_error=residual, moments=moments, constant_error=null)


def curl(g):
    # Concatenate blocks g_j cross (.) acting on the three entries of each A_j.
    return np.hstack([np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]]) for x, y, z in g.T])


def smooth(offset, h, operators):
    """Sine and cosine combined as a phase pair, with matched polarizations."""
    result = []
    directions = [*np.eye(3), *(np.array([1., y, z]) for y in (1, -1) for z in (1, -1))]
    for m in (1, 4, 8):
        for kind in ("transverse", "longitudinal"):
            data = []
            for direction in directions:
                k = direction * (2*np.pi*m/WIDTH)
                e = k/norm(k)
                u = np.cross(e, np.eye(3)[np.argmin(abs(e))])
                u /= norm(u)
                polarizations = [u, np.cross(e, u)] if kind == "transverse" else [e]
                for p in polarizations:
                    # Each column is one real phase, each row a potential component.
                    phase = offset @ k
                    a = np.stack([np.outer(f(phase), p).ravel() for f in (np.sin, np.cos)], axis=1)
                    a /= norm(k)*h
                    exact = np.column_stack((np.cross(e, p), np.zeros(3)))
                    data.append([norm(op @ a - (0 if key == "D" else exact))
                                 for key, op in operators.items()])
            data = np.asarray(data)
            result.append(dict(m=m, kind=kind, pairs=len(data),
                               rms=dict(zip(operators, np.sqrt(np.mean(data**2, axis=0)))),
                               worst=dict(zip(operators, data.max(axis=0)))))
    return result


def compare(i, sample, rings, terms):
    ids = rings[0, i][0]
    rows = np.array([sample["rows"][str(j)] for j in ids])
    check(np.isfinite(rows).all() and (rows[:, 3] > 0).all(), "invalid saved rows")
    center = ids.index(i)
    h = np.cbrt(rows[center, 3])
    offset = rows[:, :3] - rows[center, :3]
    offset -= WIDTH*np.rint(offset/WIDTH)
    d = offset/h
    radius = norm(d, axis=1)
    check(len(ids) >= 12 and max(radius) <= 4. + TOL and radius[center] == 0., "stencil mismatch")
    spatial = svd(d - d.mean(axis=0), compute_uv=False)
    q = design(d)
    f = rows[:, 4:] / h
    gradients, fits = {}, {}
    for key, exponent in [("W", -0.25), ("N", -3.)]:
        g, fit = derivative(q, exponent)
        gradients[key], fits[key] = g, fit
    gradients["D"] = gradients["N"] - gradients["W"]
    ops = {key: curl(g) for key, g in gradients.items()}
    w, n, diff = (ops[k] for k in ("W", "N", "D"))
    wide, near = (SEED + op @ f.ravel() for op in (w, n))
    gap = near - wide
    archive = close(near, sample["near"][str(i)], "saved B mismatch")
    if i == 15822:
        close(wide, terms[0, "WW"][2], "wide vector mismatch")
        close(near, terms[0, "NN"][2], "near vector mismatch")
    else:
        close(norm(wide), terms[0, "WW"][0], "wide peak mismatch")
    close(diff @ f.ravel(), gap, "linear delta")
    stats = {}
    for k, op in ops.items():
        grad = gradients[k]
        magnitudes = norm(grad, axis=0)
        stats[k] = dict(spectral_h=norm(op, 2), spectral=norm(op, 2)/h,
                        white_h=norm(op), white=norm(op)/h, largest_g_h=max(magnitudes),
                        largest_row=ids[int(magnitudes.argmax())])

    # The minimum norm lift uses all three components of the gap.
    lift, _, rank, _ = np.linalg.lstsq(diff, gap, rcond=None)
    check(rank == 3, "rank deficient delta response")
    close(diff @ lift, gap, "minimum norm response")
    perturb = svd(diff, full_matrices=False)[2][0] * 1e-6
    measured = {k: op @ (f.ravel()+perturb) - op @ f.ravel() for k, op in ops.items()}
    close(measured["N"] - measured["W"], measured["D"], "matched perturbation")
    close(norm(measured["D"]), stats["D"]["spectral_h"]*1e-6, "worst direction")

    poly = q @ np.linalg.lstsq(q, f, rcond=None)[0]
    residual = f-poly
    rem = close(diff @ residual.ravel(), gap, "residual decomposition")
    parts = np.cross(gradients["D"].T, residual)
    close(parts.sum(axis=0), gap, "neighbour sum")
    signed = parts @ (gap/norm(gap))
    order = np.argsort(-abs(signed))
    alignment = norm(gap)/(stats["D"]["spectral_h"]*norm(residual))
    check(0 <= alignment <= 1+TOL, "norm bound")
    numerics = dict(near_saved_error=archive, residual_error=rem)
    # Derivative columns in inverse Mpc/h, signed contributions in seed units.
    weights = [[j, radius[t], *(gradients["W"][:, t]/h), *(gradients["N"][:, t]/h),
                *parts[t], signed[t]] for t, j in enumerate(ids)]
    result = dict(size=len(ids), h=h, anisotropy=spatial[0]/spatial[-1],
                  radius_max=max(radius), nearest=min(radius[radius>0]), fit=fits, gains=stats,
                  controls=numerics, wide=wide.tolist(), near=near.tolist(), gap=gap.tolist(),
                  wide_norm=norm(wide), near_norm=norm(near), gap_norm=norm(gap),
                  quadratic_field=(SEED + w @ poly.ravel()).tolist(),
                  residual_norm=norm(residual), residual_component_rms=norm(residual)/np.sqrt(f.size),
                  alignment=alignment, min_perturbation=norm(lift),
                  equal_rms_sigma=norm(gap)/stats["D"]["white_h"],
                  matched_perturbation={k:norm(v) for k,v in measured.items()},
                  top=[[ids[t], signed[t], radius[t]] for t in order[:3]],
                  smooth=smooth(offset, h, ops))
    return result, weights


def measure():
    sample = json.loads((HERE / "sample.json").read_text())
    check(sample["width"] == WIDTH and sample["step"] == 130, "wrong sample")
    rings, terms = identities()
    lines = ["target row r_over_h Wx Wy Wz Nx Ny Nz gap_x gap_y gap_z along_gap"]
    out = {}
    for i in ROWS:
        out[i], weights = compare(i, sample, rings, terms)
        for j, *row in weights:
            lines.append(f"{i} {j} " + " ".join(f"{x:.14e}" for x in row))
    a, b = [out[i] for i in ROWS]
    ratio = dict(gain=a["gains"]["D"]["spectral_h"]/b["gains"]["D"]["spectral_h"],
                 residual=a["residual_norm"]/b["residual_norm"], alignment=a["alignment"]/b["alignment"])
    close(np.prod(list(ratio.values())), a["gap_norm"]/b["gap_norm"], "factorization")
    result = dict(rows=out, ratio=ratio, gap_ratio=a["gap_norm"]/b["gap_norm"])
    return json.dumps(result, indent=1, allow_nan=False) + "\n", "\n".join(lines)+"\n"


if __name__ == "__main__":
    import sys
    for name, result in zip(("comparison.json", "weights.txt"), measure()):
        path = HERE/name
        if sys.argv[1:] == ["--write"]:
            path.write_text(result)
        else:
            check(result == path.read_text(), "different record " + name)
            print(name, "matched")
