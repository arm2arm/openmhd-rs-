"""Decompose the C03 field-advection ladder errors without new runs.

Reads the Phase 1 initial exports, the endpoint snapshots and the frozen F02
targets at t = 0. Every frozen chart shift is a whole number of cells at
8^3, 16^3 and 32^3 (u*T = (1, 1/2, -1/4) fixed, (1/2, 3/4, -3/8) in the rigid
rest frame), so on these regular periodic meshes the exact target at t = 1 is
a permutation of the t = 0 target, and the exact discrete translation S of the
initial projected field is available. Then, per cell,

    B_T - target_T = (B_T - S B_0) + S (B_0 - target_0),

the transport error relative to an exact discrete translation plus the
translated initial projection misfit. The reader checks that the permuted
target reproduces the reviewed ladder error. It also reports the transport
error by radial region, a Fourier split into amplitude and phase or
polarization, the transfer function on modes shared by 16^3 and 32^3, and an
interpreted limiter indicator (the solver's potential limiter formula with
central-difference gradients in place of the solver's fitted gradients).

Diagnostic only: it changes no gate, limit or verdict. Run with
``benchmarks/m2/c03``, ``benchmarks/m2/alfven``, ``benchmarks/m2/advection``,
``scripts`` and ``reana`` on ``PYTHONPATH``. Each run folder holds
``initial.txt`` and ``stitched.txt`` (the full trace or only its
``C03_SNAPSHOT`` block).
"""

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from c03_run import canonical_index, final_cells, initial_cells, number
from review_initial import require

SCHEMA = "openmhd-c03-advection-ladder-diagnosis-v1"
SCALE = 1e-3  # A_0, the frozen field scale of the F02 fixtures
LADDER = (8, 16, 32)
# Displacement of the field relative to the evolved chart over T = 1.
FLOW = np.array([1.0, 0.5, -0.25])
RIGID = np.array([0.5, -0.25, 0.125])
RELATIVE = {"fixed": FLOW, "rigid-rest": FLOW - RIGID}
FOLDER_MOTION = {"fixed": "fixed", "rigid-rest": "rigid"}
SPHERE_RADIUS, TUBE_RADIUS = 0.2, 0.3
AXIS_E = np.array([1.0, 2.0, 3.0]) / math.sqrt(14.0)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def grid(cells, n, key):
    out = np.empty((n, n, n, 3))
    h = 1 / n
    for owner, cell in cells.items():
        i = canonical_index(owner, n)
        center = tuple((k + .5) * h for k in (i % n, i // n % n, i // n**2))
        require(tuple(cell["position"]) == center, "registered Cartesian cell")
        out[i // n**2, i // n % n, i % n] = cell[key]
    return out


def potentials(folder, n, final):
    """Centroid potentials (initial words 9:12, snapshot words 12:15)."""
    out = np.empty((n, n, n, 3))
    path = Path(folder) / ("stitched.txt" if final else "initial.txt")
    inside = not final
    with path.open("rb") as stream:
        for line in stream:
            if line.startswith(b"C03_SNAPSHOT "):
                inside = True
                continue
            if not inside or not line.startswith(b"CELL "):
                continue
            words = line.split()
            values = list(map(number, words[5:] if final else words[2:]))
            i = canonical_index(words[1].decode("ascii"), n)
            out[i // n**2, i // n % n, i % n] = values[12:15] if final else values[9:12]
    return out


def targets(path, n):
    out = np.empty((n, n, n, 3))
    lines = Path(path).read_text().splitlines()
    require(lines[0].split()[0] == "openmhd-c03-f02-targets-v1" and int(lines[0].split()[2]) == n,
            "frozen F02 target export")
    for line in lines[1:]:
        words = line.split()
        if words[0] != "CELL":
            continue
        i = canonical_index(words[1], n)
        out[i // n**2, i // n % n, i % n] = [number(w.encode("ascii")) for w in words[2:5]]
    return out


def shift(field, cells):
    """Exact periodic translation by whole cells (x, y, z) of a (z, y, x, 3) array."""
    return np.roll(field, (int(cells[2]), int(cells[1]), int(cells[0])), axis=(0, 1, 2))


def l1(x):
    """Volume-weighted vector L1 on the unit cube, over the field scale."""
    return float(np.linalg.norm(x, axis=-1).mean() / SCALE)


def distances(n, center, field):
    h = 1 / n
    c = (np.arange(n) + .5) * h
    z, y, x = np.meshgrid(c, c, c, indexing="ij")
    d = np.stack([x, y, z], axis=-1) - center
    d -= np.round(d)
    if field == "sphere":
        return np.linalg.norm(d, axis=-1), SPHERE_RADIUS
    return np.linalg.norm(d[..., :2], axis=-1), TUBE_RADIUS


def regions(error, n, center, field):
    r, radius = distances(n, center, field)
    band = math.sqrt(3) / 2 / n
    masks = {"core_r_lt_R_over_2": r < radius / 2,
             "interior": (r >= radius / 2) & (r < radius - band),
             "edge_band": abs(r - radius) <= band,
             "outside": r > radius + band}
    norm = np.linalg.norm(error, axis=-1)
    total = norm.sum()
    return {k: dict(cells=int(m.sum()), l1_over_scale=float(norm[m].sum() / n**3 / SCALE),
                    share=float(norm[m].sum() / total)) for k, m in masks.items()}


def fourier(evolved, reference):
    """Split the squared L2 error into amplitude and phase/polarization parts per mode."""
    a = np.fft.fftn(evolved, axes=(0, 1, 2))
    b = np.fft.fftn(reference, axes=(0, 1, 2))
    total = np.sum(abs(a - b) ** 2)
    amplitude = np.sum((np.linalg.norm(a, axis=-1) - np.linalg.norm(b, axis=-1)) ** 2)
    return dict(amplitude_share=float(amplitude / total), phase_polarization_share=float(1 - amplitude / total),
                energy_ratio=float(np.sum(abs(a) ** 2) / np.sum(abs(b) ** 2)))


def transfer(evolved, reference):
    """Complex per-mode transfer G(k) = <a, b> / |b|^2 keyed by integer wavevector."""
    a = np.fft.fftn(evolved, axes=(0, 1, 2))
    b = np.fft.fftn(reference, axes=(0, 1, 2))
    power = np.sum(abs(b) ** 2, axis=-1)
    gain = np.sum(a * np.conj(b), axis=-1) / np.where(power > 0, power, 1)
    n = evolved.shape[0]
    k = np.rint(np.fft.fftfreq(n, 1 / n)).astype(int)
    return gain, power, k


def shared_modes(ladder):
    """|1 - G| on wavevectors present at 16^3 and 32^3, weighted by initial power."""
    g16, p16, k16 = ladder[16]
    g32, p32, k32 = ladder[32]
    bands = {}
    for kz in range(16):
        for ky in range(16):
            for kx in range(16):
                w = (k16[kz], k16[ky], k16[kx])
                if 8 in map(abs, w):
                    continue  # Nyquist of 16^3
                j = tuple(int(np.where(k32 == c)[0][0]) for c in w)
                kmag = math.sqrt(sum(c * c for c in w))
                band = int(kmag // 2) * 2
                row = bands.setdefault(band, dict(w=0., e16=0., e32=0.))
                weight = p32[j]  # common physical weight: the finer initial power
                row["w"] += weight
                row["e16"] += weight * abs(1 - g16[kz, ky, kx])
                row["e32"] += weight * abs(1 - g32[j])
    out = []
    for band in sorted(bands):
        row = bands[band]
        if row["w"] <= 0:
            continue
        e16, e32 = row["e16"] / row["w"], row["e32"] / row["w"]
        out.append(dict(k_over_2pi_from=band, k_over_2pi_to=band + 2, power_weight=row["w"],
                        mean_abs_one_minus_gain_16=e16, mean_abs_one_minus_gain_32=e32,
                        ratio=e16 / e32 if e32 > 0 else None,
                        local_order=math.log2(e16 / e32) if e32 > 0 and e16 > 0 else None))
    return out


def limiter(potential, n):
    """Interpreted indicator: the solver's smooth potential limiter with central gradients."""
    h = 1 / n
    grad = np.stack([(np.roll(potential, -1, axis=2 - a) - np.roll(potential, 1, axis=2 - a)) / (2 * h)
                     for a in range(3)], axis=-1)  # (z, y, x, component, axis)
    low = np.zeros(potential.shape)
    high = np.zeros(potential.shape)
    concave = np.zeros(potential.shape)
    convex = np.zeros(potential.shape)
    faces = []
    for a in range(3):
        for s in (1, -1):
            peer = np.roll(potential, -s, axis=2 - a)
            peer_grad = np.roll(grad[..., a], -s, axis=2 - a)
            jump = peer - potential
            low, high = np.minimum(low, jump), np.maximum(high, jump)
            p = jump - s * h * grad[..., a]
            q = s * h * peer_grad - jump
            concave = np.maximum(concave, np.minimum(-p, -q))
            convex = np.maximum(convex, np.minimum(p, q))
            faces.append(s * h / 2 * grad[..., a])
    scale = np.ones(potential.shape)
    for extrap in faces:
        with np.errstate(divide="ignore", invalid="ignore"):
            up = np.where(extrap > 0, (high + concave) / extrap, np.inf)
            down = np.where(extrap < 0, (low - convex) / extrap, np.inf)
        scale = np.minimum(scale, np.minimum(up, down))
    increment = sum(np.abs(f) for f in faces)
    clipped = (1 - scale) * increment
    return scale, clipped, increment


def limiter_summary(potential, n, center, field):
    scale, clipped, increment = limiter(potential, n)
    r, radius = distances(n, center, field)
    band = math.sqrt(3) / 2 / n
    masks = {"core_r_lt_R_over_2": r < radius / 2,
             "interior": (r >= radius / 2) & (r < radius - band),
             "edge_band": abs(r - radius) <= band,
             "outside": r > radius + band}
    active = (scale < 1 - 1e-12).any(axis=-1)
    total = clipped.sum()
    return dict(limited_cells=int(active.sum()),
                clipped_fraction_of_face_increments=float(total / increment.sum()) if increment.sum() else 0.,
                share_by_region={k: float(clipped[m].sum() / total) if total else 0. for k, m in masks.items()},
                limited_cells_by_region={k: int((active & m).sum()) for k, m in masks.items()})


def exact_potential(n, center):
    """A_0 (1 - q)_+^4 e at the regular cell centres (the F02 sphere point potential)."""
    r, radius = distances(n, center, "sphere")
    q = (r / radius) ** 2
    return SCALE * np.clip(1 - q, 0, None)[..., None] ** 4 * AXIS_E


def case(root, field, n, motion, target_root, reviewed):
    folder = root / f"advection-{field}-n{n}-{FOLDER_MOTION[motion]}"
    initial = initial_cells(folder, n)
    final, time = final_cells(folder, n)
    require(time == 1.0, "endpoint at the frozen time")
    b0, bt = grid(initial, n, "magnetic"), grid(final, n, "magnetic")
    t0 = targets(target_root / f"{field}-{n}" / "targets.txt", n)
    cells = RELATIVE[motion] * n
    require(np.all(cells == np.rint(cells)), "whole-cell chart shift")
    tt, sb0 = shift(t0, cells), shift(b0, cells)
    total, transport, misfit = bt - tt, bt - sb0, b0 - t0
    level = next(row for row in reviewed["levels"] if row["n"] == n)
    lo, hi = level["l1_error_interval_over_scale"]
    require(lo - 1e-6 <= l1(total) <= hi + 1e-6, "permuted target reproduces the reviewed ladder error")
    center = (np.array([.5, .5, .5]) + RELATIVE[motion]) % 1
    out = dict(n=n, motion=motion, chart_shift_cells=cells.astype(int).tolist(),
               files=dict(initial_sha256=digest(folder / "initial.txt"),
                          snapshot_sha256=digest(folder / "stitched.txt"),
                          targets_sha256=digest(target_root / f"{field}-{n}" / "targets.txt")),
               reviewed_error_interval_over_scale=[lo, hi],
               total_error_over_scale=l1(total),
               initial_misfit_over_scale=l1(misfit),
               transport_error_over_scale=l1(transport),
               target_l1_over_scale=l1(t0), initial_field_l1_over_scale=l1(b0), endpoint_field_l1_over_scale=l1(bt),
               total_by_region=regions(total, n, center, field),
               transport_by_region=regions(transport, n, center, field),
               misfit_by_region=regions(shift(misfit, cells), n, center, field),
               transport_fourier=fourier(bt, sb0))
    if field == "sphere":
        a_t = potentials(folder, n, True)
        a_0 = potentials(folder, n, False)
        out["limiter_interpreted"] = dict(
            exact_potential_at_T=limiter_summary(exact_potential(n, center), n, center, field),
            evolved_potential_at_T=limiter_summary(a_t, n, center, field),
            initial_potential=limiter_summary(a_0, n, (np.array([.5, .5, .5])), field))
    return out, transfer(bt, sb0)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", type=Path, help="folder with advection-FIELD-nN-MOTION run folders")
    parser.add_argument("targets", type=Path, help="folder with FIELD-N/targets.txt")
    parser.add_argument("reviews", type=Path, help="folder with the Phase 1 ladder-FIELD-MOTION.json")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = dict(schema=SCHEMA, scale=SCALE, ladders={})
    for field in ("sphere", "tube_z"):
        for motion in ("fixed", "rigid-rest"):
            name = f"ladder-{field}-{FOLDER_MOTION[motion]}.json"
            reviewed = json.loads((args.reviews / name).read_text())
            rows, gains = [], {}
            for n in LADDER:
                row, gains[n] = case(args.runs, field, n, motion, args.targets, reviewed)
                rows.append(row)
            e = {row["n"]: row["total_error_over_scale"] for row in rows}
            d = {row["n"]: row["transport_error_over_scale"] for row in rows}
            result["ladders"][f"{field}-{FOLDER_MOTION[motion]}"] = dict(
                reviewed_sha256=digest(args.reviews / name), reviewed_passed=reviewed["passed"], levels=rows,
                order_8_32=math.log2(e[8] / e[32]) / 2, order_8_16=math.log2(e[8] / e[16]),
                order_16_32=math.log2(e[16] / e[32]),
                transport_order_8_32=math.log2(d[8] / d[32]) / 2, transport_order_16_32=math.log2(d[16] / d[32]),
                shared_mode_transfer_16_32=shared_modes(gains))
    with args.output.open("x") as stream:
        json.dump(result, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
