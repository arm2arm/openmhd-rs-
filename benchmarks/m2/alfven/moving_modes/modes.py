"""Two independent magnetic error budgets on original 8³ B01 snapshots."""
import io
import math
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
WAVE, ROOT = HERE.parent, HERE.parents[3]
sys.path[:0] = list(map(str, (WAVE, WAVE/"cleaning", WAVE.parent/"advection",
                              ROOT/"scripts", ROOT/"reana")))

from check_b01_gauge import BOOSTS, require
from certified_fans import certified_fans
from diagnose_harmonic import fit, transverse
from divergence_attribution import evaluate
from donor import surface
from oblique_wave import AMPLITUDE, E1, E2, GUIDE, point
from read_donor import geometry
from review import values
from review_initial import LOCAL_LIMIT, MEAN_LIMIT, number
import screen
from wave_errors import ERROR, OPERATORS


def avg(weights, data):
    return float(weights @ data)


def norm(data):
    return np.linalg.norm(data, axis=1)


def product(a, b):
    return np.einsum("ij,ij->i", a, b)


def limit(error, label, tolerance=LOCAL_LIMIT):
    peak = float(np.max(np.abs(error)))
    require(peak <= tolerance, f"{label} mismatch {peak}")
    return peak


def harmonic(w, field, target):
    """Use the historical B01 orientation, with independent vector energy closure."""
    axial = (field-target) @ GUIDE
    ratio = fit([(v, transverse(f), transverse(t), z)
                 for v, f, t, z in zip(w, field, target, axial)])
    gain = ratio["amplitude_ratio"]
    ref = target @ E2 + 1j*(target @ E1)
    actual = field @ E2 + 1j*(field @ E1)
    power = avg(w, abs(ref)**2)
    c = complex(ratio["in_phase"], ratio["quadrature"])
    # The unit phasor is undefined for the zero mode. Its phase energy is zero.
    phase = gain*abs(c/gain-1.)**2 if gain else 0.
    if not gain:
        ratio["phase_radians"] = None
    transverse2 = avg(w, abs(actual-c*ref)**2)/power
    axial2 = avg(w, axial**2)/power
    pieces = dict(gain=(gain-1.)**2, phase=phase, transverse=transverse2, axial=axial2)
    total = avg(w, norm(field-target)**2)/power
    limit(total-sum(pieces.values()), "helical energy")
    limit(transverse2+axial2-ratio["relative_residual_rms"]**2, "off-mode energy")
    return dict(**ratio, target_rms=math.sqrt(power), relative_error_squared=total,
                parts_squared=pieces)


def split(w, error, spatial, potential, residual):
    """Use vector L1 projections and the separate quadratic identity, in amplitude units."""
    e, s, p, r = (x/AMPLITUDE for x in (error, spatial, potential, residual))
    limit(e-s-p-r, "reconstruction additivity")
    size = norm(e)
    unit = np.divide(e, size[:, None], out=np.zeros_like(e), where=size[:, None] > 0)
    terms = dict(spatial=s, potential=p, replay=r)
    absolute = {key: avg(w, norm(x)) for key, x in terms.items()}
    projected = {key: avg(w, product(x, unit)) for key, x in terms.items()}
    l1 = avg(w, size)
    limit(l1-sum(projected.values()), "signed L1")
    powers = {key: avg(w, product(x, x)) for key, x in terms.items()}
    powers["spatial_potential"] = 2*avg(w, product(s, p))
    powers["with_replay"] = 2*avg(w, product(s+p, r))
    power = avg(w, size**2)
    limit(power-sum(powers.values()), "squared RMS")
    return dict(l1=l1, absolute=absolute, signed=projected,
                rms_squared=power, parts_squared=powers)


def face_observer(position, volume, left, right, image, counts, vertices, turns, fan):
    """Keep slivers in the limiter, including ones whose rounded fan has positive area."""
    # Subtracting O(h) coordinates can perturb area by O(eps*h²). Below
    # sqrt(eps)*h² even half the relative digits need not survive. Rebuild
    # the fan weights from exact dyadic sites, retaining each oriented face.
    cutoff = np.sqrt(np.finfo(float).eps)*np.cbrt(volume[left])**2
    slivers = np.flatnonzero(fan.area <= cutoff)
    area, center = fan.area.copy(), fan.centroid.copy()
    exact = certified_fans(position, turns, left, right, image, counts, vertices, slivers)
    for i, (span, weights) in zip(slivers, exact, strict=True):
        area[i] = weights.sum()
        triangles = (fan.v0[span]+fan.v1[span]+fan.v2[span])/3.
        center[i] = weights @ triangles / area[i]
    return area, position[left]+center, len(slivers), float(np.max(norm(center-fan.centroid)))


def operators(position, offset, volume, generator, boost, left, right, image, counts, vertices, *, turns):
    """The SVD curl and the three observers use the same paired polygon inventory."""
    op = screen.assemble(position, offset, volume, generator, boost, left, right, image, counts,
                         vertices, turns=turns)
    fan = surface(position, left, right, image, counts, vertices, turns)
    d = position[right]-position[left]+image
    rounded = dict(vol=volume, cell=position+offset, area=fan.area, face=position[left]+fan.centroid,
                   normal=d/norm(d)[:, None], image=image, left=left, right=right)
    area, face, count, shift = face_observer(position, volume, left, right, image, counts,
                                             vertices, turns, fan)
    return op, dict(rounded, face=face, area=area), rounded, count, shift


def measure(snapshot, label, expected):
    wave, frame = label.split("-")
    boost = np.array(BOOSTS[int(frame)])
    header = snapshot.split(b"\n", 1)[0].split()
    step, time = expected["step"], expected["time"]
    require(len(header) == 5 and number(header[4]) == time and int(header[3]) == expected["faces"],
            "snapshot time and face inventory")
    rows = [line.split() for line in snapshot.splitlines() if line.startswith(b"CELL ")]
    owners = [row[1] for row in rows]
    require(len(owners) == 512 and owners == sorted(set(owners)), "unique ordered cell owners")
    lookup = {owner: i for i, owner in enumerate(owners)}
    stream = io.BytesIO(snapshot)
    # Both geometry observers are instantaneous. Neither uses generator velocities.
    points, volume, _, rebuilt = geometry(stream, step, owners, lookup, None, boost, assemble=operators)
    op, mesh, rounded, count, shift = rebuilt
    require(not stream.read(), "trailing snapshot data")
    z = np.array([values(row[5:]) for row in rows])
    require(np.isfinite(z).all() and np.min(z[:, 19:21]) > 0, "finite, positive snapshot")
    w = volume/volume.sum()
    limit(volume.sum()-expected["volume"], "volume")
    limit(z[:, 7:12].sum(axis=0)-expected["gas"], "gas totals")
    limit(z[:, 19:21].min(axis=0)-[expected["minimum_density"], expected["minimum_pressure"]],
          "density and pressure")
    a, b, target, ref = z[:, 12:15], z[:, 16:19], z[:, 26:29], z[:, 29:32]
    point_ref = np.array([point(p-time*boost, time, int(wave == "standing"))["potential"]
                          for p in points])
    limit(ref-point_ref, "centroid reference")
    limit(avg(w, norm(a-ref))-expected["A_L1"], "potential L1")
    limit(w @ b-expected["volume_mean_B"], "magnetic mean")
    recovered = op.apply(a)+GUIDE
    frozen = op.apply(ref)+GUIDE
    potential = op.apply(a-ref)
    residual = b-recovered
    replay = limit(residual, "reconstructed B", screen.ABSOLUTE)
    constant = limit(op.apply(np.ones_like(a)), "constant gauge", screen.ABSOLUTE)
    for field in (recovered, frozen, target):
        limit(w @ field-GUIDE, "weighted magnetic mean", screen.ABSOLUTE)
        require(np.linalg.norm(w @ field-GUIDE)/math.sqrt(1.01) <= MEAN_LIMIT, "magnetic mean gate")
    budget = split(w, b-target, frozen-target, potential, residual)
    limit(budget["l1"]-expected[ERROR], "magnetic L1")
    div, limited = evaluate(mesh, [b, frozen, target])
    signed = [limit(div[0, :, j]-z[:, 32+j], key) for j, key in enumerate(OPERATORS)]
    raw = abs(evaluate(rounded, [b])[0][0, :, 2]-z[:, 34])
    slivers = dict(certified=count, max_centroid_shift=shift, rounded_limited_max=float(raw.max()),
                   rounded_limited_misses=int(np.count_nonzero(raw > LOCAL_LIMIT)))
    diagnostics = {}
    for key, d, n in zip(("native", "frozen", "target"), div, limited):
        limit(w @ d[:, 1:], "paired divergence closure")
        rms = {name: math.sqrt(avg(w, column**2)) for name, column in zip(OPERATORS, d.T)}
        diagnostics[key] = dict(rms=rms, limited_components=int(n))
    for k in OPERATORS:
        limit(diagnostics["native"]["rms"][k]-expected["divergence_rms"][k], k+" RMS")
    modes = dict(magnetic=harmonic(w, b-GUIDE, target-GUIDE),
                 frozen=harmonic(w, frozen-GUIDE, target-GUIDE),
                 potential=harmonic(w, a, ref),
                 centered_potential=harmonic(w, a-w @ a, ref-w @ ref))
    result = dict(time=time, step=step, faces=len(mesh["left"]), modes=modes, budget=budget,
                  divergence=diagnostics, signed_peak_error=dict(zip(OPERATORS, signed)),
                  replay_max=replay, constant_max=constant, slivers=slivers)
    cells = {key.decode(): delta.tolist() for key, delta in zip(owners, residual)}
    return result, cells
