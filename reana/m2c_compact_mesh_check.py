"""Compare the fast triangle integrals with independent F02 rational endpoint records."""

from fractions import Fraction as F

import numpy as np
from compact_cell import sqrt_bounds
from compact_field import center, profile
from fourier_cell import cross, dot, minus
from m2b_periodic_geometry import cartesian, irregular
from m2c_compact_mesh import cell_fields
from m2c_compact_quadrature import triangle_means
from m2c_shared_face_spatial import positions


def compare_cells(snapshot, reference):
    kind, time = snapshot["field"], F(snapshot["time"])
    records = reference["cells"]
    ids = [c["id"] for c in snapshot["cells"]]
    if (
        snapshot["schema"] != "openmhd-f02-cells-v1"
        or reference["schema"] != "openmhd-f02-volume-reference-v1"
        or kind != reference["field"]
        or time != F(reference["time"])
        or not ids
        or len(ids) != len(set(ids))
        or ids != [c["id"] for c in records]
    ):
        raise ValueError("different endpoint or cell identities")
    width = F(snapshot["absolute_width"])
    if not 0 < width <= F(1, 10**7) or width != F(reference["absolute_width"]):
        raise ValueError("different reference tolerances")
    axis = profile(kind)[1]
    nlo, nhi = sqrt_bounds(F(dot(axis, axis)))
    origin = np.asarray(center(time), dtype=float)
    output = []
    for cell, record in zip(snapshot["cells"], records):
        v = [tuple(map(F, p)) for p in cell["vertices"]]
        volume = F(record["volume"])
        triangles = []
        coeff = []
        measured = F(0)
        for face in cell["outward_faces"]:
            a = v[face[0]]
            for j in range(1, len(face) - 1):
                b, c = v[face[j]], v[face[j + 1]]
                twice = cross(minus(b, a), minus(c, a))
                measured += dot(twice, a) / 6
                triangles.append((a, b, c))
                coeff.append(tuple(q / (2 * volume) for q in cross(twice, axis)))
        if measured != volume or volume <= 0:
            raise ValueError("oriented cell volume mismatch")
        scale = max(sum(abs(row[k]) for row in coeff) for k in range(3))
        raw = np.asarray(triangles, dtype=float)
        if any(
            F.from_float(float(x)) != q
            for tri, r in zip(triangles, raw)
            for p, s in zip(tri, r)
            for q, x in zip(p, s)
        ):
            raise ValueError(
                "calibration vertices must reproduce the original binary64 coordinates"
            )
        lo, hi, visits = triangle_means(raw, kind, origin, float(width * nlo / (2 * scale)))
        old = record["cell_average_b"]
        if len(old) != 3:
            raise ValueError("invalid original field")
        bands = []
        for k in range(3):
            bot = top = F(0)
            for row, lower, upper in zip(coeff, lo, hi):
                q = row[k]
                ends = (q * F.from_float(float(lower)), q * F.from_float(float(upper)))
                bot += min(ends)
                top += max(ends)
            ends = (bot / nlo, bot / nhi, top / nlo, top / nhi)
            a, b = min(ends), max(ends)
            al, ar = map(F, old[k])
            if not (0 <= ar - al <= width and 0 <= b - a <= width and al <= b and a <= ar):
                raise ArithmeticError("disjoint or excessively wide cell-average intervals")
            bands.append([str(a), str(b)])
        output.append(
            dict(id=cell["id"], cell_average_b=bands, triangle_evaluations=int(visits.sum()))
        )
    return dict(field=kind, time=str(time), cells=output)


def mesh_endpoint(n, family, kind, time):
    pts = positions(n, family)
    cubic = family == "regular"
    mesh = cartesian(n, pts) if cubic else irregular(n, pts)
    lo, hi, info = cell_fields(n, mesh, cubic, kind, time)
    v = mesh["vol"]
    # Enclose the volume-weighted sum without cancellation-dependent compensation.
    rounding = 4 * np.finfo(float).eps * len(v) * (v @ np.maximum(abs(lo), abs(hi)))
    low, high = v @ lo - rounding, v @ hi + rounding
    if not np.all((low <= 0) & (0 <= high)):
        raise ArithmeticError("periodic total magnetic field excludes zero")
    return dict(
        n=n,
        family=family,
        field=kind,
        time=time,
        cells=len(pts),
        periodic_flux_lower=low.tolist(),
        periodic_flux_upper=high.tolist(),
        minimum=lo.min(axis=0).tolist(),
        maximum=hi.max(axis=0).tolist(),
        **info,
    )
