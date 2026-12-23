"""Certified localized cell averages, with the faces split over processes.

usage: reference.py xy|xyz N CERTIFIED.npz PROCESSES   (repeat a known result)
"""
import multiprocessing
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "reana"))
from m2c_localized_volume import tetrahedral_means  # noqa: E402
from m2c_shared_face_localized import cell_reference  # noqa: E402
from m2c_shared_face_spatial import ordered_polygons, polygon_moments  # noqa: E402

AXIS = np.eye(3)[2]
SHARED = {}


def volume_part(mesh, vertices, groups, exponents):
    """Sums of `volume_reference` in reana/m2c_localized_refinement.py."""
    count = len(mesh["vol"])
    gradients, volumes, changes = np.zeros((count, 3)), np.zeros(count), np.zeros(count)
    for ix, d, e, weights, _ in polygon_moments(mesh, ordered_polygons(mesh, vertices, groups)):
        face, normals = mesh["face"][ix], mesh["normal"][ix]
        for owners, images, sign in ((mesh["left"][ix], 0, 1),
                                     (mesh["right"][ix], mesh["image"][ix], -1)):
            origin = mesh["generators"][owners] + images
            heights = sign*np.einsum("fk,fk->f", face - origin, normals)
            if np.any(heights <= 0):
                raise ValueError("nonpositive reference cone height")
            tetra_volumes = weights*heights[:, None]/3
            faces = np.broadcast_to(face[:, None, :], d.shape)
            bases = np.broadcast_to(origin[:, None, :], d.shape)
            tetra = np.stack((bases, faces, faces+d, faces+e), axis=2).reshape(-1, 4, 3)
            parts = [tetrahedral_means(tetra[k:k+96], exponents)[:2]
                     for k in range(0, len(tetra), 96)]
            means = np.concatenate([p[0] for p in parts]).reshape(*weights.shape, 3)
            gaps = np.concatenate([p[1] for p in parts]).reshape(weights.shape)
            np.add.at(gradients, owners, np.einsum("fv,fvk->fk", tetra_volumes, means))
            np.add.at(volumes, owners, tetra_volumes.sum(axis=1))
            np.add.at(changes, owners, np.einsum("fv,fv->f", tetra_volumes, gaps))
    return gradients, volumes, changes


def part(k):
    mesh, vertices, groups, exponents, parts = SHARED["job"]
    own = {size: group[k::parts] for size, group in groups.items() if group[k::parts]}
    _, surface, bounds, _ = cell_reference(mesh, vertices, own, exponents, 2)
    rows = (surface, bounds, *volume_part(mesh, vertices, own, exponents))
    used = np.flatnonzero(rows[3])
    return used, [row[used] for row in rows]


def average(mesh, vertices, groups, exponents, processes, path):
    parts = 4*processes
    SHARED["job"] = mesh, vertices, groups, exponents, parts
    count = len(mesh["vol"])
    sums = [np.zeros((count, 3)), np.zeros(count), np.zeros((count, 3)),
            np.zeros(count), np.zeros(count)]
    with multiprocessing.get_context("fork").Pool(processes) as pool:
        for used, rows in pool.imap(part, range(parts)):
            for total, row in zip(sums, rows):
                total[used] += row
    surface, bounds, gradients, volumes, _ = sums
    if np.max(np.abs(volumes/mesh["vol"] - 1)) > 1e-10:
        raise ValueError("independent volume integration uses incomplete cells")
    volume = np.cross(gradients/volumes[:, None], AXIS)
    uncertainty = bounds + np.linalg.norm(surface - volume, axis=1)
    np.savez(path, volume=mesh["vol"], centroids=mesh["cell"], average=volume,
             surface=surface, uncertainty=uncertainty)


def main(name, n, certified, processes):
    from m2b_periodic_geometry import irregular_with_ridges
    from m2c_localized_refinement import B_SCALE
    from m2c_shared_face_spatial import positions
    exponents = {"xy": (1, 1, 0), "xyz": (1, 1, 1)}[name]
    mesh, vertices, groups = irregular_with_ridges(int(n), positions(int(n), "seed1"))
    path = Path(f"repeat-{name}-{n}.npz")
    average(mesh, vertices, groups, exponents, int(processes), path)
    new, old = np.load(path), np.load(certified)
    gap = float(np.max(np.abs(new["average"] - old["average"])))/B_SCALE
    print(f"REPEAT {name} {n} average {gap:.3e} uncertainty "
          f"{float(np.max(new['uncertainty']))/B_SCALE:.3e} {float(np.max(old['uncertainty']))/B_SCALE:.3e}")
    return gap <= 1e-12


if __name__ == "__main__":
    sys.exit(not main(*sys.argv[1:]))
