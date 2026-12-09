"""Post hoc diagnosis of the two C03 Phase 2 failures, from archived data only (no new run).

Blast: where the 16^3 common-grid error of the remapped 64^3 Voronoi endpoint against
Athena++ CT128 sits, and how it compares with the CT 32->64 and 64->128 differences in
the same cells. Cells are classified by the CT128 state: the hot cavity, the shocked
front (any other cell that departs from the ambient state) and the ambient medium.

Vortex: the per-step minimum density and pressure of the 16^3, 32^3 and 64^3 fixed runs
and the 64^3 rigid run, and the step at which the rigid run leaves the fixed one.

Usage: diagnose_phase2.py DIAG_DIR OUT.json
DIAG_DIR holds common-blast-n64-{fixed,rigid}.npz and history-vortex-*.txt (written by
report/dump_common.py on Newton).
"""

import json
import sys
from pathlib import Path

import numpy as np

CHANNELS = ("dens", "mom1", "mom2", "mom3", "Etot", "press", "Bcc1", "Bcc2", "Bcc3", "magnetic_energy")
FIELDS = ("dens", "press", "Etot", "mom1", "magnetic_vector", "magnetic_energy")
REGIONS = ("cavity", "front", "ambient")


def channel(grid, name):
    """A scalar channel, or the magnitude of the cell-centred field difference later."""
    if name == "magnetic_vector":
        return grid[..., [CHANNELS.index(f"Bcc{k}") for k in (1, 2, 3)]]
    return grid[..., CHANNELS.index(name)]


def l1(a, b, mask):
    """Volume-weighted L1 sum over the masked cells, divided by all cells, so regions add up."""
    d = np.abs(a - b)
    if d.ndim == 4:
        d = np.sqrt((d ** 2).sum(axis=-1))
    return float(d[mask].sum() / mask.size)


def classify(ct128, cavity_pressure=5.0, ambient_tol=0.02):
    """Region masks from the CT128 state: the hot cavity, the shocked front and the ambient."""
    rho, p = channel(ct128, "dens"), channel(ct128, "press")
    cavity = p > cavity_pressure
    ambient = ~cavity & (np.abs(rho - 1) < ambient_tol) & (np.abs(p - 1) < ambient_tol)
    front = ~cavity & ~ambient
    return dict(cavity=cavity, front=front, ambient=ambient)


def blast(path):
    with np.load(path) as a:
        v, c32, c64, c128 = (a[k] for k in ("voronoi", "ct32", "ct64", "ct128"))
    masks = classify(c128)
    out = dict(cells={k: int(m.sum()) for k, m in masks.items()}, fields={})
    every = np.ones(c128.shape[:3], bool)
    for name in FIELDS:
        V, A, B, C = (channel(g, name) for g in (v, c32, c64, c128))
        row = dict(voronoi_ct128=l1(V, C, every), ct64_ct128=l1(B, C, every), ct32_ct64=l1(A, B, every), regions={})
        for region in REGIONS:
            m = masks[region]
            row["regions"][region] = dict(voronoi_ct128=l1(V, C, m), ct64_ct128=l1(B, C, m), ct32_ct64=l1(A, B, m))
            row["regions"][region]["share"] = row["regions"][region]["voronoi_ct128"] / row["voronoi_ct128"]
        # Does the Voronoi endpoint continue the CT refinement trend? Compare V - CT128 with
        # the last CT step CT128 - CT64: their correlation and the projection coefficient.
        dv, step = (V - C).ravel(), (C - B).ravel()
        row["trend_correlation"] = float(dv @ step / np.sqrt((dv @ dv) * (step @ step)))
        row["trend_coefficient"] = float(dv @ step / (step @ step))
        out["fields"][name] = row
    return out


def history(path):
    h = np.loadtxt(path)
    return dict(step=h[:, 0].astype(int), t=h[:, 1], rho_min=h[:, 2], p_min=h[:, 3], cfl_over_dt=h[:, 4])


def vortex(folder):
    runs = {k: history(folder / f"history-vortex-{k}.txt") for k in ("n16-fixed", "n32-fixed", "n64-fixed", "n64-rigid")}
    out = dict(runs={}, probe_times=[0.10, 0.15, 0.17, 0.175, 0.1774])
    for key, h in runs.items():
        i = int(h["p_min"].argmin())
        out["runs"][key] = dict(
            last_step=int(h["step"][-1]), last_t=float(h["t"][-1]),
            p_min=float(h["p_min"][i]), p_min_t=float(h["t"][i]), rho_min=float(h["rho_min"].min()),
            p_min_at=[float(h["p_min"][min(np.searchsorted(h["t"], t), len(h["t"]) - 1)]) for t in out["probe_times"]],
        )
    f, r = runs["n64-fixed"], runs["n64-rigid"]
    n = min(len(f["t"]), len(r["t"]))
    if not np.allclose(f["t"][:n], r["t"][:n], rtol=0, atol=1e-12):
        raise ValueError("fixed and rigid vortex clocks differ")
    rel = (r["p_min"][:n] - f["p_min"][:n]) / f["p_min"][:n]
    departure = {}
    for threshold in (1e-3, 1e-2, 1e-1):
        j = int(np.argmax(np.abs(rel) > threshold))
        departure[f"{threshold:g}"] = dict(step=int(r["step"][j]), t=float(r["t"][j]))
    tail = slice(n - 11, n)
    out["rigid_departure"] = dict(
        relative_pressure_departure=departure,
        last_steps=r["step"][tail].tolist(),
        rigid_p_min=r["p_min"][tail].tolist(),
        fixed_p_min=f["p_min"][tail].tolist(),
        rigid_decline_per_step=float(-np.diff(r["p_min"][tail]).mean()),
        fixed_decline_per_step=float(-np.diff(f["p_min"][tail]).mean()),
        rho_min_relative_difference_at_last_step=float((r["rho_min"][n - 1] - f["rho_min"][n - 1]) / f["rho_min"][n - 1]),
    )
    return out


def main(folder, target):
    folder = Path(folder)
    report = dict(
        schema="openmhd-c03-phase2-diagnosis-v1",
        scope="post hoc diagnosis of archived Phase 2 data; no run, limit or verdict changes",
        blast={rid: blast(folder / f"common-blast-n64-{rid}.npz") for rid in ("fixed", "rigid")},
        vortex=vortex(folder),
    )
    Path(target).write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    main(*sys.argv[1:3])
