"""Reconstruct transported factors, active forces and two-species budgets."""
from pathlib import Path
import re
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"remap"))
from active import check_step, reference, state, values
from frozen import (Mesh, centroids, check, edit_errors, evaluate, fit,
                    force_errors, normalized, parse, peak, require)
from overlap import compare_edit
from review import DT

COMMON = ("mixed", "resume", "fixed", "plus", "minus")
KEYS = [f"transport-{mode}-8" for mode in COMMON+("off", "equal")]
KEYS += ["transport-mixed-4", "transport-mixed-16"]
KEYS += [f"balanced-{mode}-8" for mode in COMMON]


def sample(b, shift, n):
    """Trilinear evaluation by offsets on the complete x-fastest node array."""
    z, y, x = np.indices((n, n, n)).reshape(3, -1)
    point = np.column_stack((x, y, z))-n*shift
    base = np.floor(point).astype(int)
    fraction = point-base
    out = np.zeros_like(b)
    for bits in np.ndindex(2, 2, 2):
        weights = np.where(bits, fraction, 1-fraction).prod(axis=1)
        ix, iy, iz = ((base+bits) % n).T
        out += weights*b[ix+n*(iy+n*iz)]
    require(np.all(out > 0) and np.isfinite(out).all(), "interpolation")
    return out/out.max()


def translated(mesh, f, reference_b, motion):
    """Repeat the backtrace after moving both species by one PM spacing."""
    n = mesh.n
    a = f["active"]
    errors = []
    for axis in range(3):
        offset = np.eye(3)[axis]/n
        dm = f["dm"].copy()
        dm[:, 1:4] = (dm[:, 1:4]+offset) % 1
        order = np.roll(np.arange(n**3).reshape((n,)*3), 1, axis=2-axis).ravel()
        v = f["rows"][:, order]
        mass = f["gas"][:, 8]
        shift = ((v.T @ (mass[:, None]*(motion+offset)))/(mass @ v)[:, None])
        b = sample(reference_b, shift, n)
        after = evaluate(mesh, dict(f, dm=dm), normalized(v, b))
        errors.append([check(after["a"]-a["a"], "translated force"),
                       check(after["energy"]-a["energy"], "translated energy")])
    return np.max(errors, axis=0).tolist()


def boost(mode):
    return {"plus":1, "minus":-1}.get(mode, 0)*np.array([1., -0.5, 0.25])


def physical(f, mode, tick):
    g, p = f["gas"], f["dm"]
    u = boost(mode)
    v = g[:, 9:12]/g[:, 8:9]
    rest = g[:, 12]-g[:, 8]*(v @ u-0.5*(u @ u))
    return dict(ids=f["ids"], mass=g[:, 8], gas_x=g[:, :3]-tick*DT*u,
                gas_v=v-u, energy=rest, density=g[:, 8]/g[:, 6],
                pressure=g[:, 7], field=g[:, 13:16], dm_x=p[:, 1:4]-tick*DT*u,
                dm_v=p[:, 4:7]-u, gas_force=f["active"]["a"][:-64],
                dm_force=f["active"]["a"][-64:])


def frames_at_rest(rest, moving):
    maxima = {}
    for step, (a, b) in enumerate(zip(rest, moving, strict=True)):
        require(a["ids"] == b["ids"], "boosted identity")
        for key in a.keys()-{"ids"}:
            diff = a[key]-b[key]
            if key.endswith("_x"):
                diff -= np.round(diff)
            if step == 0:
                check(diff, "boosted initial "+key)
            maxima[key] = max(maxima.get(key, 0.), peak(diff))
    return maxima


def audit(key, raw):
    require(key in KEYS, key)
    law, mode, n = key.split("-")
    mesh = Mesh(int(n))
    move = law == "transport"
    rows = iter(raw.decode("ascii").splitlines())
    b = np.ones(mesh.n**3)
    records, windows, lab, hashes = [], [], [], set()
    for step in range(9):
        label = "START" if not step else ("EDIT" if step % 2 else "END")
        tick = step//2
        count = 64 if not step or mode == "fixed" else 65-(step-1)//2 % 2
        if label == "END":
            kdk = values(rows, "KDK", 7)
        f = parse(rows, mesh, count, label, tick)
        ids, g, p, w = state(f)
        edit = label == "EDIT"
        iterations, residual = 0, 0.
        if not step:
            require([int(i, 16) for i in ids] == [(40 << 64)+i for i in range(64)],
                    "initial gas catalog")
            check(p[:, 4:7]-boost(mode), "initial particles")
        if edit and mode != "fixed":
            b, iterations, residual = fit(w, g[:, 8], b, prev["active"]["grid"])
        if not step or (edit and mode != "fixed"):
            origin, anchor, owners = centroids(f), b, ids
        require(owners == ids, "motion changed an owner")
        # No cell can traverse half the unit box in these short controls.
        # Recover each chart from the coordinates independently of Rust winding.
        motion = centroids(f)-origin
        motion -= np.round(motion)
        require(peak(motion) < 0.001, "ambiguous centroid motion")
        shift = (w.T @ (g[:, 8:9]*motion))/(g[:, 8] @ w)[:, None]
        if move:
            b = sample(anchor, shift, mesh.n)
        saved = values(rows, "FACTORS", mesh.n**3)
        require(saved.max() == 1 and saved.min() > 0, "factor normalization")
        factor_error = check(saved-b, "motion and fit")
        model = f["active"] = evaluate(mesh, f, normalized(w, b))
        energy, diagonal, it, error = values(rows, "MODEL", 4)
        require(it == iterations and 0 <= error <= 1e-12, ("iterations", key, it, iterations))
        check(error-residual, "node residual", 1e-13)
        check([energy-model["energy"], diagonal-model["diagonal"]], "PM energy")
        forces = np.array([values(rows, "FORCE", 3) for _ in range(count+64)])
        force_error = check(forces-model["a"], "active force")
        kinetic = 0.5*p[:, 0] @ np.sum(p[:, 4:7]**2, axis=1)
        totals = f["totals"] = np.r_[g[:, 8:13].sum(axis=0), p[:, 0].sum(),
                    p[:, 0] @ p[:, 4:7], kinetic, energy, diagonal]
        diff = force_errors(f, model["a"])
        if mode == "fixed":
            check(diff, "unnecessary correction")
        records.append(dict(label=label, totals=totals.tolist(), entries=f["entries"],
            bound=f["bound"], pressure=float(g[:, 7].min()), iterations=iterations,
            residual=error, factor_ratio=float(b.max()/b.min()), force_error=force_error,
            motion=peak(motion), shift=peak(shift), factor_change=peak(b-anchor),
            factor_error=factor_error, difference=diff, comparison=reference(mesh, f),
            div=np.sqrt(g[:, 6] @ g[:, 16:19]**2).tolist()))
        if move:
            records[-1]["translated"] = translated(mesh, f, anchor, motion)
        lab.append(physical(f, mode, tick))
        if not step:
            initial = totals
        elif edit:
            check(totals[:10]-prev["totals"][:10], "edit")
            require(np.array_equal(prev["dm"][:, :7], p[:, :7]), "edit moved particles")
            errors = edit_errors(prev["active"], model)
            check(model["grid"]/prev["active"]["grid"]-1, "relative grid error", 1.01e-12)
            jump = float(energy-prev["totals"][10])
            window = dict(jump=jump, edit=errors)
            if mode == "fixed":
                require(ids == prev["ids"] and np.array_equal(g, prev["gas"]), "unexpected edit")
            else:
                ref_jump = float(f["energy"][0]-prev["energy"][0])
                window["volume"] = compare_edit(mesh, state(prev), state(f), ref_jump)
            windows.append(window)
        else:
            windows[-1].update(check_step(mode, prev, f, kdk))
            delta = totals-initial
            check(delta[[0, 5]], "mass")
            check(delta[1:4]+delta[6:9], "momentum")
            line = next(rows)
            require(re.fullmatch(r"HASH \[(?:[0-9a-f]{2}, ){31}[0-9a-f]{2}\]", line), "hash")
            hashes.add(line)
        prev = f
    require(len(hashes) == 4 and not list(rows), "trace end")
    work = np.array([r["work"] for r in windows])
    require((totals[9] == 0 and peak(work) == 0) if mode == "off" else
            (peak(p[:, 4:7]-boost(mode)) > 0 and peak(work[:, 0]) > 0), "kick activity")
    if move and mode != "fixed":
        require(max(r["factor_change"] for r in records) > 0, "missing transport")
    change = float(delta[[4, 9, 10]].sum()-delta[11])
    check(sum(r["jump"]+r["drift"] for r in windows)-change, "energy partition")

    def rms(data):
        return np.sqrt(np.mean(np.square(data), axis=0)).tolist()

    comparison = {k:rms([r["comparison"][k] for r in records]) for k in ("4", "32", "256")}
    require(np.all(np.array(comparison["256"][:2]) < comparison["4"][:2]), "refined force")
    return dict(rms=rms([r["difference"] for r in records]), comparison=comparison,
                change=change, windows=windows, frames=records), lab
