"""One independent reference or one profile on a frozen periodic localized field."""
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
from time import monotonic

import numpy as np

from m2b_o02 import face_divergence, norms
from m2b_periodic_geometry import irregular_with_ridges
from m2c_localized_volume import gradient, tetrahedral_means
from m2c_polynomial_reference import SUPPORT, potential
from m2c_shared_face_localized import cell_reference
from m2c_shared_face_map import Stream, sha
from m2c_shared_face_spatial import encode_fields, ordered_polygons, polygon_moments, positions


LABELS = {
    "point": ("periodic-ls-quadratic-point-curl-v1", "a-point-b-point-v1"),
    "shared": ("periodic-shared-face-quadratic-curl-v1", "a-point-b-cell-average-v1"),
}
CUBIC_LABELS = {
    "point": ("periodic-ls-cubic-point-curl-v1", "a-point-b-point-v1"),
    "shared": ("periodic-shared-face-cubic-curl-v1", "a-point-b-cell-average-v1"),
}
CUBIC_SUPPORTS = ("cubic-compact-metric", "cubic-2p25-metric")
CUBIC_TERMS = ((0, 0, 0), (0, 0, 1), (0, 0, 2), (0, 1, 1), (0, 1, 2),
               (0, 2, 2), (1, 1, 1), (1, 1, 2), (1, 2, 2), (2, 2, 2))
BACKGROUND = [0.3, -0.2, 0.4]
B_SCALE = 1 / SUPPORT


def get_geometry(selection):
    n, family = selection["n"], selection["mesh"]
    if n not in (8, 16, 32, 64) or family not in ("seed1", "seed2", "seed3"):
        raise ValueError("unregistered localized mesh")
    literal = gzip.decompress(Path("generator-words.gz").read_bytes())
    generators = np.frombuffer(literal, dtype="<f8").reshape(n**3, 3)
    if not np.array_equal(generators, positions(n, family)):
        raise ValueError("literal generator samples differ")
    return irregular_with_ridges(n, generators)


def field_values(mesh, exponents, component):
    values = np.zeros_like(mesh["cell"])
    values[:, component] = potential(mesh["cell"], exponents)
    return values


def volume_reference(mesh, vertices, groups, exponents, component):
    nc = len(mesh["vol"])
    gradient_integrals = np.zeros((nc, 3))
    volumes = np.zeros(nc)
    changes = np.zeros(nc)
    visits = 0
    profile = ordered_polygons(mesh, vertices, groups)
    for indices, d, e, weights, _ in polygon_moments(mesh, profile):
        face = mesh["face"][indices]
        normals = mesh["normal"][indices]
        for owners, images, sign in ((mesh["left"][indices], 0, 1),
                                     (mesh["right"][indices], mesh["image"][indices], -1)):
            origin = mesh["generators"][owners] + images
            heights = sign * np.einsum("fk,fk->f", face-origin, normals)
            if np.any(heights <= 0):
                raise ValueError("nonpositive reference cone height")
            tetra_volumes = weights * heights[:, None] / 3
            faces = np.broadcast_to(face[:, None, :], d.shape)
            bases = np.broadcast_to(origin[:, None, :], d.shape)
            tetra = np.stack((bases, faces, faces+d, faces+e), axis=2).reshape(-1, 4, 3)
            means, gaps = np.empty((len(tetra), 3)), np.empty(len(tetra))
            for start in range(0, len(tetra), 96):
                end = start + 96
                means[start:end], gaps[start:end], work = tetrahedral_means(tetra[start:end], exponents)
                visits = max(visits, int(work.max()))
            average = means.reshape(*weights.shape, 3)
            np.add.at(gradient_integrals, owners, np.einsum("fv,fvk->fk", tetra_volumes, average))
            np.add.at(volumes, owners, tetra_volumes.sum(axis=1))
            np.add.at(changes, owners, np.einsum("fv,fv->f", tetra_volumes, gaps.reshape(weights.shape)))
    partition_error = float(np.max(np.abs(volumes/mesh["vol"] - 1)))
    if partition_error > 1e-10:
        raise ValueError("independent volume integration uses incomplete cells")
    b = np.cross(gradient_integrals/volumes[:, None], np.eye(3)[component])
    return b, changes/volumes, partition_error, visits


def reference(selection, mesh, vertices, groups, exponents, component):
    start = monotonic()
    covariance, surface, bounds, surface_work = cell_reference(mesh, vertices, groups, exponents, component)
    surface_seconds = monotonic() - start
    start = monotonic()
    volume, change, defect, volume_work = volume_reference(mesh, vertices, groups, exponents, component)
    volume_seconds = monotonic() - start
    gap = np.linalg.norm(surface-volume, axis=1)
    uncertainty = bounds + gap
    point = np.cross(gradient(mesh["cell"] - np.floor(mesh["cell"]) - 0.5, exponents), np.eye(3)[component])
    np.savez_compressed("observations.npz", volume=mesh["vol"], centroids=mesh["cell"],
                        average=volume, surface=surface, point=point, uncertainty=uncertainty,
                        surface_bounds=bounds, volume_embedded_change=change)
    values = field_values(mesh, exponents, component)
    encoded = encode_fields(mesh, values, selection["mean"], covariance)
    return dict(metric_input_sha256=sha256(encoded).hexdigest(),
                surface_bound=float(max(bounds))/B_SCALE, volume_surface_gap=float(max(gap))/B_SCALE,
                reference_uncertainty=float(max(uncertainty))/B_SCALE,
                volume_embedded_change=float(max(change))/B_SCALE,
                partition_defect=defect, passed=bool(max(uncertainty)/B_SCALE <= 1e-5),
                surface_seconds=surface_seconds, volume_seconds=volume_seconds,
                max_surface_visits=surface_work, max_volume_visits=volume_work)


def third_polygon_moments(d, e, weights, normals):
    """Analytic central third moments of the existing oriented triangle fan."""
    def tangent(delta):
        offset = np.einsum("fvi,fi->fv", delta, normals)
        if np.max(abs(offset)) > 64 * np.finfo(float).eps * 3:
            raise ValueError("polygon leaves its bisector beyond coordinate roundoff")
        return delta - offset[:, :, None] * normals[:, None, :]

    d, e = tangent(d), tangent(e)
    sum_edges = d + e
    result = np.zeros((len(weights), len(CUBIC_TERMS)))
    for k, (i, j, l) in enumerate(CUBIC_TERMS):
        for weight, term in ((2, d), (2, e), (1, sum_edges)):
            result[:, k] += weight * np.einsum(
                "fv,fv,fv,fv->f", weights, term[:, :, i], term[:, :, j], term[:, :, l])
    return result / (30 * weights.sum(axis=1)[:, None])


def fit_profile(selection, mesh, vertices, groups, exponents, component):
    operator, support = selection["operator"], selection["support"]
    if operator not in LABELS or support not in ("rings", "metric", "compact-metric", *CUBIC_SUPPORTS):
        raise ValueError("unknown periodic curl profile")
    cubic = support in CUBIC_SUPPORTS
    labels = CUBIC_LABELS if cubic else LABELS
    covariance = np.empty((len(mesh["area"]), 3, 3))
    third = np.empty((len(covariance), len(CUBIC_TERMS)), dtype="<f8") if cubic and operator == "shared" else None
    for ix, d, e, weights, cov in polygon_moments(mesh, ordered_polygons(mesh, vertices, groups)):
        covariance[ix] = cov
        if third is not None:
            third[ix] = third_polygon_moments(d, e, weights, mesh["normal"][ix])
    values = field_values(mesh, exponents, component)
    encoded = encode_fields(mesh, values, selection["mean"], covariance)
    extended = b"M2CCUB01" + third.tobytes() if third is not None else b""
    Path("input.bin").write_bytes(encoded + extended)
    executable = gzip.decompress(Path("native.gz").read_bytes())
    if sha256(executable).hexdigest() != selection["binary_sha256"]:
        raise ValueError("incorrect native curl executable")
    program = Path("curl-profiles")
    program.write_bytes(executable)
    program.chmod(0o700)
    start = monotonic()
    child = subprocess.run([str(program.resolve()), "input.bin", "native.bin",
                            str(selection["threads"]), operator, support],
                           capture_output=True, timeout=1650)
    seconds = monotonic() - start
    Path("native.stderr").write_bytes(child.stderr)
    child.check_returncode()
    reader = Stream("native.bin")
    profile, fitted_support, sampling = reader.label(), reader.label(), reader.label()
    nc = len(mesh["vol"])
    if (profile, sampling) != labels[operator] or fitted_support != support or reader.count() != nc:
        raise ValueError("invalid measured curl profile")
    raw = reader.array(nc * 6).reshape(nc, 6)
    if reader.reader.read(1) or not np.isfinite(raw).all():
        raise ValueError("incomplete or nonfinite curl output")
    field, volume = raw[:, :3], mesh["vol"]
    volsum = math.fsum(volume)
    mean_error = [math.fsum(v*x for v, x in zip(volume, field[:, k])) / volsum - mean
                  for k, mean in enumerate(selection["mean"])]
    divergence = {name: norms(raw[:, k], volume) for k, name in enumerate(
        ("cell_ls", "face_mean", "face_limited"), 3
    )}
    independent = face_divergence(mesh, field)
    gap = float(np.max(abs(independent - raw[:, 4])))/B_SCALE
    face_sum = abs(divergence["face_mean"]["signed_mean"])/B_SCALE
    np.savez_compressed("observations.npz", volume=volume, field=field, divergence=raw[:, 3:],
                        arithmetic_face_divergence=independent)
    report = dict(metric_input_sha256=sha256(encoded).hexdigest(), native_sha256=sha("native.bin"),
                sampled_field=sampling, native_seconds=seconds, divergence=divergence,
                mean_error=mean_error, scaled_mean_error=max(map(abs, mean_error))/B_SCALE,
                signed_shared_face_sum=face_sum, independent_face_difference=gap,
                passed=gap <= 1e-12 and face_sum <= 1e-12)
    if extended:
        report["third_moment_input_sha256"] = sha256(extended).hexdigest()
    return report


def main():
    selection = json.loads(Path("case.json").read_bytes())
    for name, pin in selection["inputs"].items():
        if sha(name) != pin:
            raise ValueError("changed released input " + name)
    exponents = tuple(selection["exponents"])
    component = selection["component"]
    if (selection["threads"] != 2 or selection["mean"] not in ([0., 0., 0.], BACKGROUND)
            or len(exponents) != 3 or any(type(p) is not int or p < 0 for p in exponents)
            or sum(exponents) > 3 or type(component) is not int or component not in range(3)):
        raise ValueError("unregistered localized potential or allocation")
    start = monotonic()
    mesh, vertices, groups = get_geometry(selection)
    geometry_seconds = monotonic() - start
    evaluate = {"reference": reference, "profile": fit_profile}[selection["mode"]]
    result = evaluate(selection, mesh, vertices, groups, exponents, component)
    result.update(schema="openmhd.m2c.localized-curl-refinement.v1", case=selection, cells=len(mesh["vol"]),
                  faces=len(mesh["area"]), b_scale=B_SCALE, geometry_seconds=geometry_seconds,
                  observations_sha256=sha("observations.npz"))
    Path("result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
