"""Finite-volume F02 magnetic reference on the actual shared faces of the moving solver."""

import hashlib

import numpy as np
from compact_field import AMPLITUDE, center, profile
from m2c_compact_quadrature import EPS, triangle_means
from m2c_shared_face_spatial import polygons


def cartesian_fans(n, mesh):
    for left in range(0, len(mesh["left"]), 384):
        ix = np.arange(left, min(left + 384, len(mesh["left"])))
        normal = mesh["normal"][ix]
        axes = np.argmax(normal, axis=1)
        if not np.array_equal(normal, np.eye(3)[axes]):
            raise ValueError("expected oriented Cartesian faces")
        u = np.eye(3)[(axes + 1) % 3] / (2 * n)
        v = np.eye(3)[(axes + 2) % 3] / (2 * n)
        d = np.stack((-u - v, u - v, u + v, -u + v), axis=1)
        yield ix, d, np.roll(d, -1, axis=1)


def cell_fields(n, mesh, cubic, kind, time, chart_shift=(0, 0, 0), *, width=1.0e-7, budget=200000):
    """Return per-component enclosures for the integral of n cross A divided by volume."""
    fans = cartesian_fans(n, mesh) if cubic else polygons(n, mesh)
    return integrate_faces(mesh, fans, kind, time, chart_shift, width, budget)


def integrate_faces(mesh, fans, kind, time, chart_shift, width, budget):
    _, axis, _ = profile(kind)
    direction = np.asarray(axis, dtype=float) / np.linalg.norm(axis)
    shift = np.asarray(chart_shift, dtype=float)
    if shift.shape != (3,) or not np.isfinite(shift).all() or not (0 < width < float(AMPLITUDE)):
        raise ValueError("invalid compact field width or chart")
    origin = np.asarray(center(time), dtype=float) - shift
    vol = np.asarray(mesh["vol"], dtype=float)
    left, right = mesh["left"], mesh["right"]
    ncell = len(vol)
    nface = len(left)
    if not (
        right.shape == left.shape == (nface,)
        and nface
        and ncell
        and np.all(vol > 0)
        and np.isfinite(vol).all()
        and np.all(mesh["area"] > 0)
        and np.all((left >= 0) & (left < ncell) & (right >= 0) & (right < ncell))
    ):
        raise ValueError("invalid finite-volume mesh")
    area = np.bincount(left, weights=mesh["area"], minlength=ncell) + np.bincount(
        right, weights=mesh["area"], minlength=ncell
    )
    if np.any(area <= 0) or not np.isfinite(area).all():
        raise ValueError("open or nonfinite cell surface")
    # Reserve margin for nonplanarity and summation. Sum of |(dS x e)_i| <= total surface area.
    target = 0.5 * width * np.minimum(vol[left] / area[left], vol[right] / area[right])
    total = np.zeros((ncell, 3))
    uncertainty = np.zeros_like(total)
    closure = np.zeros_like(total)
    moment = np.zeros(ncell)
    variation = np.zeros(ncell)
    tri_count = np.zeros(ncell, dtype=np.int64)
    seen = np.zeros(nface, dtype=bool)
    geometry = hashlib.sha256()
    evaluated = 0
    maximum = 0
    triangles = 0
    for ix, d, e in fans:
        if (
            len(ix) != len(np.unique(ix))
            or np.any(ix < 0)
            or np.any(ix >= nface)
            or np.any(seen[ix])
            or d.shape != e.shape
            or d.shape[0] != len(ix)
            or d.shape[1] < 3
            or d.shape[2] != 3
            or not np.array_equal(e, np.roll(d, -1, axis=1))
        ):
            raise ValueError("invalid shared face fan inventory")
        seen[ix] = True
        point = mesh["face"][ix]
        normals = mesh["normal"][ix]
        area_vector = 0.5 * np.cross(d, e)
        projected = np.einsum("fvd,fd->fv", area_vector, normals)
        if (
            not np.all(projected > 0)
            or np.max(abs(projected.sum(axis=1) / mesh["area"][ix] - 1)) > 2e-9
            or np.max(abs(np.linalg.norm(normals, axis=1) - 1)) > 2e-12
        ):
            raise ValueError("outward fan disagrees with original face area or orientation")
        actual_area = np.linalg.norm(area_vector, axis=2).sum(axis=1)
        if np.any(actual_area > mesh["area"][ix] * (1 + 2e-9)):
            raise ValueError("triangulated surface exceeds the stored planar area")
        base = np.broadcast_to(point[:, None, :], d.shape)
        vertices = np.stack((base, base + d, base + e), axis=2)
        sizes = np.broadcast_to(target[ix, None], d.shape[:2])
        lo, hi, visits = triangle_means(
            vertices.reshape(-1, 3, 3), kind, origin, sizes.ravel(), budget=budget
        )
        lo, hi = lo.reshape(d.shape[:2]), hi.reshape(d.shape[:2])
        coeff = np.cross(area_vector, direction)
        flux = np.einsum("fvd,fv->fd", coeff, (lo + hi) / 2)
        err = np.einsum("fvd,fv->fd", abs(coeff), (hi - lo) / 2)
        # Rounding in cross products is bounded by the edge norms even for slivers.
        metric_pad = 32 * EPS * np.linalg.norm(d, axis=2) * np.linalg.norm(e, axis=2)
        err += (metric_pad * hi).sum(axis=1)[:, None]
        absolute = (np.linalg.norm(area_vector, axis=2) * hi).sum(axis=1)
        for owners, shift, sign in ((left[ix], 0, 1), (right[ix], mesh["image"][ix], -1)):
            arm = point - shift - mesh["generators"][owners]
            dv = sign * np.einsum("fvd,fd->fv", area_vector, arm) / 3
            if not np.all(dv > 0):
                raise ValueError("nonpositive oriented tetrahedron")
            np.add.at(moment, owners, dv.sum(axis=1))
            np.add.at(closure, owners, sign * area_vector.sum(axis=1))
            np.add.at(total, owners, sign * flux)
            np.add.at(uncertainty, owners, err)
            np.add.at(variation, owners, absolute)
            np.add.at(tri_count, owners, d.shape[1])
        for a, fmt in (
            (ix, "<i8"),
            (left[ix], "<i8"),
            (right[ix], "<i8"),
            (mesh["image"][ix], "<i8"),
            (point, "<f8"),
            (d, "<f8"),
        ):
            geometry.update(np.ascontiguousarray(a, dtype=fmt).tobytes())
        evaluated += int(visits.sum())
        maximum = max(maximum, int(visits.max()))
        triangles += len(visits)
    vol_error = np.max(abs(moment / vol - 1))
    surface_error = np.max(np.linalg.norm(closure, axis=1) / area)
    if not np.all(seen) or not (vol_error <= 2e-9 and surface_error <= 2e-9):
        raise ValueError("incomplete faces, cell volume or oriented closure")
    field = total / vol[:, None]
    err = uncertainty / vol[:, None] + (64 * EPS * (tri_count + 1) * variation / vol)[:, None]
    lower = np.nextafter(field - err, -np.inf)
    upper = np.nextafter(field + err, np.inf)
    if (
        not np.isfinite(lower).all()
        or not np.isfinite(upper).all()
        or np.any(upper - lower > width)
    ):
        raise ArithmeticError("per-cell compact magnetic reference width exceeded")
    return (
        lower,
        upper,
        dict(
            faces=nface,
            triangles=triangles,
            triangle_evaluations=evaluated,
            max_evaluations_per_triangle=maximum,
            maximum_component_width=float(np.max(upper - lower)),
            maximum_relative_volume_discrepancy=float(vol_error),
            maximum_relative_oriented_closure=float(surface_error),
            face_fan_sha256=geometry.hexdigest(),
        ),
    )
