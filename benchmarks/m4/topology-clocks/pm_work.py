"""Independent endpoint check of the short 27-cell gravity experiment.

Use NumPy and SciPy. Rebuild the Voronoi volumes and centroids from the
prescribed paths, then sum the cloud-in-cell potential in Fourier space.
"""
from itertools import permutations, product
import json
from pathlib import Path
import sys
import numpy as np
from scipy.spatial import ConvexHull, Voronoi

from verify_gravity import H, read, require


def centres(t):
    # Rust owner ID increases with x fastest.
    grid = np.indices((3, 3, 3)).reshape(3, -1)[::-1].T
    sites = np.array([1/8, 7/16, 13/16])[grid]
    sites[13, 0] += (t - H * (3/8 + 1/2048)) / 8
    images = [sites]
    images.extend(sites + shift for shift in product((-1, 0, 1), repeat=3) if any(shift))
    vor = Voronoi(np.concatenate(images), qhull_options="Qbb Qc Qz")
    volume, centre = [], []
    for i, site in enumerate(sites):
        region = vor.regions[vor.point_region[i]]
        require(region and -1 not in region, "unbounded periodic cell")
        vertices = vor.vertices[region] - site
        triangles = vertices[ConvexHull(vertices).simplices]
        weights = abs(np.linalg.det(triangles)) / 6
        volume.append(np.sum(weights))
        centre.append(site + np.average(triangles.sum(axis=1)/4, axis=0, weights=weights))
    require(min(volume) > 0 and abs(sum(volume) - 1) < 1e-12, "volume closure")
    return sites, np.asarray(centre), np.asarray(volume)


def energy(x, masses):
    # Separate transforms resolve the complete self term for each carrier.
    side = 8
    scaled = (x % 1) * side
    lower = scaled.astype(int)
    fraction = scaled - lower
    stencil = np.zeros((len(x), side, side, side))
    for corner in product((0, 1), repeat=3):
        j = (lower + corner) % side
        w = np.where(np.array(corner), fraction, 1-fraction)
        stencil[(np.arange(len(x)),) + tuple(j.T)] = masses * w.prod(axis=1)
    k = np.fft.fftfreq(side, 1/side) * (2*np.pi)
    k2 = k[:, None, None]**2 + k[None, :, None]**2 + k[None, None, :]**2
    k2[0, 0, 0] = np.inf
    density = np.fft.fftn(stencil, axes=(1, 2, 3))
    kernel = -2 * np.pi / k2
    deposited = (kernel * abs(density.sum(axis=0))**2).sum()
    diagonal = (kernel * (abs(density)**2).sum(axis=0)).sum()
    return np.array([deposited, deposited-diagonal])


def split(data):
    start, end = data["START"][0], data["END"][0]
    sites, x0, volume = centres(0)
    _, x1, _ = centres(2*H)
    gas = np.array([volume * (1 + 0.03*np.sin(2*np.pi*sites[:, 1])),
                    [c[1] for c in data["CELL"]]])
    require(max(abs(gas.sum(axis=1) - [start[3], end[3]])) < 1e-12, "gas masses")
    grid = (np.indices((4, 4, 4)).reshape(3, -1)[::-1].T + 0.25)/4
    dm = (grid - .04*np.sin(2*np.pi*grid), np.array([p[1:4] for p in data["DM"]]))
    kinetic = sum(np.dot(p[4:], p[4:]) for p in data["DM"]) / 32
    require(abs(kinetic-end[12]) < 1e-12, "particle kinetic energy")
    potential = {}
    for g, m, d in product((0, 1), repeat=3):
        x = np.concatenate(((x0, x1)[g], dm[d]))
        mass = np.concatenate((gas[m], np.full(64, 1/16)))
        potential[g, m, d] = energy(x, mass)
    mismatch = max(np.max(abs(potential[i, i, i] - row[13:15]))
                   for i, row in enumerate((start, end)))
    require(mismatch < 1e-11, "endpoint potential differs from Rust")
    # Average the six orders of substitution so mixed terms do not depend
    # on an arbitrary choice of which species changed first.
    pieces = np.zeros((3, 2))
    for order in permutations(range(3)):
        flags = [0, 0, 0]
        for j in order:
            previous = potential[tuple(flags)]
            flags[j] = 1
            pieces[j] += (potential[tuple(flags)] - previous)/6
    closure = potential[1, 1, 1] - potential[0, 0, 0] - pieces.sum(axis=0)
    require(max(abs(closure)) < 1e-12, "potential decomposition")
    hydro, dark = end[7] - start[7], end[12] - start[12]
    return dict(potential_mismatch=float(mismatch), hydro=hydro, dm_kinetic=dark,
                centroid=pieces[0].tolist(), mass=pieces[1].tolist(),
                particles=pieces[2].tolist(), gas_defect=(hydro+pieces[:2].sum(axis=0)).tolist(),
                dm_defect=(dark+pieces[2]).tolist(),
                total=(hydro+dark+pieces.sum(axis=0)).tolist())


if __name__ == "__main__":
    import gzip
    archive = json.loads(gzip.decompress(Path(sys.argv[1]).read_bytes()))
    result = {key: {mode: split(read(mode, traces[mode])) for mode in ("mixed", "equal", "off")}
              for key, traces in archive.items()}
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
