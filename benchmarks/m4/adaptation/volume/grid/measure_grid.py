"""Audit the lab kicks and remap, then independently undo the prescribed boost."""
from pathlib import Path
import sys
import numpy as np
from run import KEYS

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"transport"))
from measure import DT, Mesh, audit, check, check_step, frames_at_rest, parse, require, values
from budget import partition, source, total


def numbers(v):
    return " ".join(str(float(x)) for x in v)


def transform(frame, u, offset, lines):
    """Keep the original oriented polygons and rows. Undo the Galilean boost
    in the gas integrals and in the stored particle positions and momenta."""
    g, p = frame["gas"].copy(), frame["dm"].copy()
    g[:, :3] -= offset
    g[:, 12] += 0.5*g[:, 8]*(u @ u) - g[:, 9:12] @ u
    g[:, 9:12] -= g[:, 8:9]*u
    p[:, 1:4] -= offset
    p[:, 4:7] -= u
    cells, particles = iter(g), iter(p)
    for i, line in enumerate(lines):
        if line.startswith("GAS "):
            lines[i] = " ".join(line.split(maxsplit=4)[:4])+" "+numbers(next(cells))
        elif line.startswith("DM "):
            lines[i] = " ".join(line.split(maxsplit=2)[:2])+" "+numbers(next(particles))
    require(next(cells, None) is None and next(particles, None) is None, "frame counts")


def read_frame(mesh, rows, label, tick, count):
    f = parse(rows, mesh, count, label, tick)
    factors = values(rows, "FACTORS", mesh.n**3)
    energy, diagonal, _, _ = values(rows, "MODEL", 4)
    f["active"] = {"a":np.array([values(rows, "FORCE", 3) for _ in range(count+64)])}
    g, p = f["gas"], f["dm"]
    kinetic = 0.5*p[:, 0] @ np.sum(p[:, 4:7]**2, axis=1)
    f["totals"] = np.r_[g[:, 8:13].sum(axis=0), p[:, 0].sum(),
                        p[:, 0] @ p[:, 4:7], kinetic, energy, diagonal]
    return f, factors, energy, diagonal


def analyze(key, raw):
    require(key in KEYS, key)
    law, mode, n = key.split("-")
    require(not mode.startswith("re"), "duplicate restart")
    mesh = Mesh(int(n))
    grid = law == "grid"
    u = np.array([1., -0.5, 0.25])*{"plus":1, "minus":-1, "fast":16}.get(mode, 0)
    lines = raw.decode("ascii").splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith("KDK ")]
    require(len(starts) == 4, "gravity steps")
    tag = "GRID " if grid else "FRAME "
    cuts = [i-int(i > 0 and lines[i-1].startswith("KDK "))
            for i, line in enumerate(lines) if line.startswith(tag)]
    require(len(cuts) == 9 and cuts[0] == 0 and cuts[2::2] == starts, "frame boundaries")
    cuts.append(len(lines))
    aligned, parts, extra = [], [], []
    edits = 0.
    fit = 0.
    for step, (lo, hi) in enumerate(zip(cuts[:-1], cuts[1:], strict=True)):
        label = "START" if not step else ("EDIT" if step % 2 else "END")
        tick = step//2
        t = tick*DT
        count = 64 if not step or mode == "fixed" else 65-(step-1)//2 % 2
        rows = iter(lines[lo:hi])
        if label == "END":
            kdk = values(rows, "KDK", 7)
        offset = u*t if grid else np.zeros(3)
        if label == "EDIT" and mode != "fixed":
            fit = t
        if grid:
            frame = values(rows, "GRID", 10)
            require(np.array_equal(frame, np.r_[fit, u, fit*u, offset]), "grid epoch")
        f, b, energy, diagonal = read_frame(mesh, rows, label, tick, count)
        a = source(mesh, f, offset, b, energy, diagonal)
        extra.append(dict(factors=b, potential=np.array([energy, diagonal])))
        tot = f["totals"]
        if not step:
            initial = tot
            check(f["dm"][:, 4:7]-u, "initial velocity")
        elif label == "EDIT":
            check(tot[:10]-previous["totals"][:10], "lab edit budget")
            edits += float(energy-prior["energy"])
        else:
            require(next(rows).startswith("HASH "), "missing checkpoint")
            step_info = check_step(mode, previous, f, kdk)
            parts.append(partition(prior, a, step_info["work"]))
            dp = tot-previous["totals"]
            check(dp[1:4]+dp[6:9], "lab momentum")
            if grid:
                # The exact Galilean change of each species' work is u·Δp.
                # Recompute the work independently from both kicks below.
                kdk[4] -= u @ dp[1:4]
                kdk[5] -= u @ dp[6:9]
                aligned.append("KDK "+numbers(kdk))
        require(next(rows, None) is None, "trailing frame data")
        if grid:
            frame_lines = lines[lo+1+int(label == "END"):hi]
            transform(f, u, offset, frame_lines)
            aligned.extend(frame_lines)
        previous, prior = f, a

    # Reuse the unchanged independent solver for the stationary-grid records.
    # In grid coordinates the boost is zero, including after re-anchoring.
    if grid:
        base = mode if mode in ("fixed", "equal") else "mixed"
        summary, states = audit(f"transport-{base}-{n}", ("\n".join(aligned)+"\n").encode())
    else:
        summary, states = audit(key, raw)
    for state, fields in zip(states, extra, strict=True):
        state.update(fields)
    summary["lab"] = total(initial, tot, edits, parts)
    summary["intervals"] = parts
    check(summary["lab"]["change"]-summary["change"], "energy under inverse boost")
    return summary, states


def compare_cases(cases):
    for key, (summary, states) in cases.items():
        law, mode, n = key.split("-")
        if mode in ("plus", "minus", "fast"):
            errors = frames_at_rest(cases[f"{law}-mixed-{n}"][1], states)
            summary["boost"] = errors
            if law == "grid" and mode != "fast":
                check(list(errors.values()), (key, "matched boost"))
    a, b = [np.array([r["totals"] for r in cases[f"grid-{m}-8"][0]["frames"]])
            for m in ("mixed", "equal")]
    cases["grid-mixed-8"][0]["equal_clock"] = check(a-b, "integrated clocks", 1e-9)
    return {k:v[0] for k, v in cases.items()}
