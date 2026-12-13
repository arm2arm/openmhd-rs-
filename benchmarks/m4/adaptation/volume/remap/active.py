"""Independent force, work and edit checks on the active trajectories."""
import gzip
import re
import numpy as np
from frozen import (RETAINED, Mesh, Sites, check, cic, edit_errors, evaluate,
                    fit, force_errors, normalized, parse, peak, require)
from overlap import compare_edit
from review import DT, FIELD
from sample import force_comparisons
from translation import displacements, summarize


def values(rows, tag, count):
    name, *fields = next(rows).split()
    data = np.array(fields, float)
    require(name == tag and len(fields) == count and np.isfinite(data).all(), tag)
    return data


def reference(mesh, frame):
    """Check the unmodified integral independently, on this path's polyhedra."""
    g, p, w = frame["gas"], frame["dm"], frame["rows"]
    m, vol = np.r_[g[:, 8], p[:, 0]], g[:, 6]
    check(vol.sum()-1, "volume", 1e-12)
    check((vol @ w)*mesh.n**3-1, "uniform")
    check(vol @ g[:, 13:16]-FIELD, "mean field", 1e-9)
    kinetic = np.sum(g[:, 9:12]**2, axis=1)/(2*g[:, 8])
    magnetic = 0.5*np.sum(g[:, 13:16]**2, axis=1)
    check((2/3)*((g[:, 12]-kinetic)/vol-magnetic)-g[:, 7], "pressure")
    dark = cic(mesh.n, p[:, 1:4])
    a, phi = mesh.solve(np.concatenate((w, dark)), m)
    own = mesh.particle_self(dark, p[:, 0])
    check(frame["energy"]-0.5*np.array([m @ phi, p[:, 0] @ own]), "volume energy")
    phi[len(g):] -= own
    check(phi-np.r_[g[:, 22], p[:, 10]], "volume potential")
    check(a-np.concatenate((g[:, 19:22], p[:, 7:10])), "volume force")
    check(m @ a, "volume impulse")
    return force_comparisons(mesh, g, dark, frame["triangles"], frame["owner"], w, a, m)


def state(frame):
    return tuple(frame[key] for key in ("ids", "gas", "dm", "rows"))


def check_step(mode, first, last, record):
    steps, mixed, gcl, projection, gas_work, dm_work, residual = record
    require(steps == (1 if mode == "equal" else 4) and mixed == int(mixed) and
            (mixed > 0) == (mode != "equal") and mixed >= 0 and
            0 <= gcl <= 1e-12 and 0 <= projection <= 1e-9 and 0 <= residual <= 1e-10,
            ("step diagnostics", record))
    require(first["ids"] == last["ids"], "owner change inside step")
    g, p = first["gas"], first["dm"]
    h, q = last["gas"], last["dm"]
    scale = 0 if mode == "off" else 0.5*DT
    start, end = (f["active"]["a"]*scale for f in (first, last))
    u, v = start[:len(g)], end[:len(g)]
    kick = g[:, 8] @ u+h[:, 8] @ v
    delta = last["totals"]-first["totals"]
    check(delta[1:4]-kick, "gas kick")
    check(delta[6:9]+kick, "reciprocal particle kick")
    w = g[:, 9:12]/g[:, 8:9]+0.5*u
    z = h[:, 9:12]/h[:, 8:9]-0.5*v
    gas = g[:, 8] @ np.sum(w*u, axis=1)+h[:, 8] @ np.sum(z*v, axis=1)
    check(gas_work-gas, "gas work")
    mid = p[:, 4:7]+start[-64:]
    check((p[:, 1:4]+DT*mid) % 1-q[:, 1:4], "drift")
    check(mid+end[-64:]-q[:, 4:7], "closing kick")
    particle = 0.5*p[:, 0] @ np.sum((mid+p[:, 4:7])*start[-64:]+
                                    (mid+q[:, 4:7])*end[-64:], axis=1)
    check(dm_work-particle, "particle work")
    error = check(delta[[4, 9]]-[gas_work, dm_work], "mechanical budget")
    return dict(mixed=int(mixed), work=[gas_work, dm_work], error=error,
                gcl=gcl, projection=projection, drift=float(delta[[4, 9, 10]].sum()-delta[11]))


def original(mode):
    source = RETAINED/(("mixed" if mode == "resume" else mode)+".gz")
    rows = gzip.decompress(source.read_bytes()).decode().splitlines()
    return iter(r for r in rows if not r.startswith("HASH "))


def review(key, raw):
    law, mode, n = key.split("-")
    mesh = Mesh(int(n))
    balanced = law == "balanced"
    require(balanced or law == "sites", "unknown assignment")
    rows = iter(raw.decode("ascii").splitlines())
    prior = original(mode) if not balanced and mesh.n == 8 else None
    b = np.ones(mesh.n**3)
    records, windows, hashes = [], [], set()
    shifts = []
    for step in range(9):
        label = "START" if not step else ("EDIT" if step % 2 else "END")
        tick = step//2
        count = 64 if not step or mode == "fixed" else 65-(step-1)//2 % 2
        if label == "END":
            kdk = values(rows, "KDK", 7)
            if prior:
                check(values(prior, "KDK", 7)-np.r_[2, kdk[1:]], "old retained kicks")
        f = parse(rows, mesh, count, label, tick)
        ids, g, p, w = state(f)
        iterations, residual = 0, 0.
        edit = label == "EDIT"
        if not step:
            require([int(i, 16) for i in ids] == [(40 << 64)+i for i in range(64)],
                    "initial identities")
            sites = Sites(f)
        if balanced:
            if edit and mode != "fixed":
                b, iterations, residual = fit(w, g[:, 8], b, prev["active"]["grid"])
            saved = values(rows, "FACTORS", mesh.n**3)
            require(saved.max() == 1 and saved.min() > 0, "factor normalization")
            check(b-saved, "reconstructed factors")
            if step and (not edit or mode == "fixed"):
                require(np.array_equal(saved, old_b), "changed factors during motion")
            old_b = saved
            weights = normalized(w, b)
        else:
            if edit:
                sites.transfer(prev, f)
            elif step:
                sites.drift(prev, f)
            sample = np.array([values(rows, "SITE", 4) for _ in range(64)])
            mass = g[:, 8] @ sites.w
            check(sample[:, 0]-mass, "site mass", 1e-13)
            delta = sample[:, 1:]-sites.x
            check(delta-np.round(delta), "site drift")
            weights = sites.rows(mesh.n)
        model = f["active"] = evaluate(mesh, f, weights)
        if edit and mode in ("mixed", "fixed"):
            f["assigned"] = weights
            shifts.extend(displacements(mesh, f, b if balanced else None, mode == "fixed"))
        energy, diagonal, it, error = values(rows, "MODEL", 4)
        require(it == iterations and 0 <= error <= 1e-12, ("iterations", it, iterations))
        check(error-residual, "node residual", 1e-13)
        check([energy-model["energy"], diagonal-model["diagonal"]], "model potential")
        forces = np.array([values(rows, "FORCE", 3) for _ in range(count+64)])
        force_error = check(forces-model["a"], "active force")
        particle_ke = 0.5*p[:, 0] @ np.sum(p[:, 4:7]**2, axis=1)
        totals = f["totals"] = np.r_[g[:, 8:13].sum(axis=0), p[:, 0].sum(),
                    p[:, 0] @ p[:, 4:7], particle_ke, energy, diagonal]
        if prior:
            gas_diag = 0.5*mass @ mesh.particle_self(cic(mesh.n, sites.x), mass)
            recorded = np.r_[tick*DT, count, 64, totals[:11], energy-diagonal-gas_diag,
                             g[:, 7].min(), g[:, 6] @ g[:, 13:16]]
            check(values(prior, label, 19)-recorded, "old retained diagnostic")
        diff = force_errors(f, model["a"])
        if balanced and mode == "fixed":
            check(diff, "unnecessary correction")
        records.append(dict(label=label, totals=totals.tolist(), entries=f["entries"],
            bound=f["bound"], pressure=float(g[:, 7].min()), iterations=iterations,
            residual=error, factor_ratio=float(b.max()/b.min()), force_error=force_error,
            difference=diff, comparison=reference(mesh, f),
            div=np.sqrt(g[:, 6] @ g[:, 16:19]**2).tolist()))
        if not step:
            initial = totals
            require(initial[9] == 0, "initial particles")
        elif edit:
            check(totals[:10]-prev["totals"][:10], "edit")
            require(np.array_equal(prev["dm"][:, :7], p[:, :7]), "edit moved particles")
            errors = edit_errors(prev["active"], model)
            jump = float(energy-prev["totals"][10])
            if not balanced:
                check(jump, "site jump", 1e-12)
            else:
                check(model["grid"]/prev["active"]["grid"]-1, "relative grid error", 1.01e-12)
            window = dict(jump=jump, edit=errors)
            if mode == "fixed":
                require(ids == prev["ids"] and np.array_equal(g, prev["gas"]), "unexpected edit")
            else:
                ref_jump = float(f["energy"][0]-prev["energy"][0])
                window["volume"] = compare_edit(mesh, state(prev), state(f), ref_jump)
            windows.append(window)
        else:
            windows[-1].update(check_step(mode, prev, f, kdk))
            check((totals-initial)[[0, 5]], "mass")
            delta = totals-initial
            check(delta[1:4]+delta[6:9], "momentum")
            line = next(rows)
            require(re.fullmatch(r"HASH \[(?:[0-9a-f]{2}, ){31}[0-9a-f]{2}\]", line), "hash")
            hashes.add(line)
        prev = f
    require(len(hashes) == 4 and not list(rows) and (not prior or not list(prior)), "trace end")
    work = np.array([r["work"] for r in windows])
    require((totals[9] == 0 and peak(work) == 0) if mode == "off" else
            (totals[9] > 0 and peak(work[:, 0]) > 0), "kick activity")
    change = float(delta[[4, 9, 10]].sum()-delta[11])
    check(sum(r["jump"]+r["drift"] for r in windows)-change, "energy partition")

    def rms(data):
        return np.sqrt(np.mean(np.square(data), axis=0)).tolist()

    comparison = {k:rms([r["comparison"][k] for r in records]) for k in ("4", "32", "256")}
    require(np.all(np.array(comparison["256"][:2]) < comparison["4"][:2]), "refined force")
    return dict(rms=rms([r["difference"] for r in records]), comparison=comparison,
                change=change, windows=windows, frames=records,
                translation=summarize(shifts) if shifts else {})
