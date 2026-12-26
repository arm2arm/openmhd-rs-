"""Foreground dust column to each star in the two isolated discs."""
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from scipy.spatial import ConvexHull, Voronoi, cKDTree

from measure import picture

HERE = Path(__file__).resolve().parent
DUST_FRACTION = .30
MAX_K = 8000.


def inputs(root, case):
    path = root / case / "restart.bin"
    frame = path.with_name("frame-0100.bin")
    record = json.loads((HERE / "evidence.json").read_text())["cases"][case]
    last = (HERE / record["frame_index"]).read_text().splitlines()[-1].split("\t")
    if (sha256(path.read_bytes()).hexdigest() != record["restart_sha256"] or
            last[0] != "100" or sha256(frame.read_bytes()).hexdigest() != last[-1]):
        raise ValueError(f"{case} does not match the final state")
    return path, picture(frame)


def geometry(path, gas):
    """Use the f64 generators, not the centres of mass in the f32 movie."""
    data = np.frombuffer(path.read_bytes(), "<f8")
    n = int(data.view("<u8")[41])
    width = data[17:20]
    if np.any(width != 500.) or data.view("<u8")[20] != 0:
        raise ValueError("expected an isolated 500 kpc box")
    j = 42 + 13*n
    a = data[42:j].reshape(n, 13)
    bodies = data[j+1:j+1+int(data.view("<u8")[j])*11].reshape(-1, 11)
    bulge = bodies[bodies[:, 1].view("<u8") == 2]
    centre = np.average(bulge[:, 5:8], axis=0, weights=bulge[:, 2]*1.e10)
    sites = a[:, 1:4] - centre
    mass, metals = a[:, 4]*1.e10, a[:, 9]*1.e10
    np.testing.assert_array_equal(mass.astype("<f4"), gas[:, 6])
    if not ((metals >= 0) & (metals <= mass)).all():
        raise ValueError("invalid metal mass")
    internal = (a[:, 5] - .5*(a[:, 6:9]**2).sum(axis=1)/a[:, 4])/a[:, 4]
    np.testing.assert_allclose(internal, gas[:, 9], rtol=2e-6, atol=1e-5)
    np.testing.assert_allclose(data[13], 5/3)
    # Neutral primordial gas proxy. The effective multiphase pressure is
    # not a cold phase temperature, so use the independent SFR flag too.
    kelvin = internal*(data[13]-1)*1.e6*1.67262192595e-27/(.82*1.380649e-23)
    mass_dust = np.where((kelvin < MAX_K) | (gas[:, 8] > 0), DUST_FRACTION*metals, 0)
    if not np.any(mass_dust):
        # The unevolved initial conditions have no gas eligible for dust.
        stats = dict(gas_cells=n, dusty_cells=0, dust_msun=0., max_relative_volume_error=None)
        return (sites, np.zeros(n), []), stats
    mesh = Voronoi(sites)
    adj = [[] for _ in sites]
    for i, j in mesh.ridge_points:
        adj[i].append(j)
        adj[j].append(i)
    density = np.zeros(n)
    cells = []
    errors = []
    for i in np.flatnonzero(mass_dust > 0):
        region = mesh.regions[mesh.point_region[i]]
        if -1 in region or not region:
            raise ValueError("dust in an unbounded region")
        vertices = mesh.vertices[region]
        # All dusty cells must be interior to the isolated 500 kpc box.
        if np.any(vertices + centre <= 0.) or np.any(vertices + centre >= width):
            raise ValueError("check the outer boundary before integrating this cell")
        volume = ConvexHull(vertices).volume
        errors.append(abs(volume/gas[i, 7] - 1))
        density[i] = mass_dust[i]/volume
        cells.append((i, sites[adj[i]]-sites[i], vertices.min(0), vertices.max(0)))
    if max(errors) > 1e-6:
        raise ValueError("reconstructed and saved gas volumes disagree")
    stats = dict(gas_cells=n, dusty_cells=len(cells), dust_msun=float(mass_dust.sum()),
                 max_relative_volume_error=float(max(errors)))
    return (sites, density, cells), stats


def column(x, axis, geometry):
    """Sum rho_dust ds from each 3D star towards +z (x,y) or -y (x,z)."""
    sites, density, cells = geometry
    line, sign = (2, 1) if axis == 1 else (1, -1)
    sky = [0, axis]
    plane = x[:, sky]
    tree = cKDTree(plane)
    sigma = np.zeros(len(x))
    for i, d, lower, upper in cells:
        a, b = lower[sky], upper[sky]
        # The sky rectangle is only a rejection filter. Clip each ray against
        # all the Voronoi bisectors below, including sideways neighbours.
        p = np.asarray(tree.query_ball_point((a+b)/2, (b-a).max()/2+1e-10, p=np.inf), int)
        near = upper[line] if sign == 1 else -lower[line]
        p = p[((plane[p] >= a) & (plane[p] <= b)).all(axis=1) & (sign*x[p, line] < near)]
        if not len(p):
            continue
        rel = x[p]-sites[i]
        # t is measured from the site's depth and increases towards the eye.
        # (ray - site) . d <= d . d / 2 bounds t above or below.
        rhs = .5*np.einsum("ij,ij->i", d, d) - rel[:, sky] @ d[:, sky].T
        den = sign*d[:, line]
        pos, neg = den > 0, den < 0
        high = (rhs[:, pos]/den[pos]).min(axis=1)
        low = (rhs[:, neg]/den[neg]).max(axis=1)
        length = np.maximum(0., high - np.maximum(low, sign*rel[:, line]))
        length[(rhs[:, den == 0] < 0).any(axis=1)] = 0.
        sigma[p] += density[i]*length
    if not (np.isfinite(sigma).all() and np.all(sigma >= 0)):
        raise ValueError("invalid column")
    return sigma


def direct_column(star, axis, geometry):
    """Independent check using the nearest generator along a single line.

    The squared distance to site i at depth t, minus t², is h_i - 2 t t_i.
    As t increases, the lower convex hull of (t_i, h_i) gives the nearest
    sites in sequence. It needs no Voronoi facets or projected search.
    """
    sites, density, _ = geometry
    line, sign = (2, 1) if axis == 1 else (1, -1)
    z = sign*sites[:, line]
    h = z**2 + (sites[:, 0]-star[0])**2 + (sites[:, axis]-star[axis])**2
    hull = ConvexHull(np.column_stack((z, h))).vertices
    hull = np.roll(hull, -np.argmin(z[hull]))
    chain = hull[:np.argmax(z[hull])+1]
    if density[chain[0]] != 0 or density[chain[-1]] != 0 or np.any(np.diff(z[chain]) <= 0):
        raise ValueError("unexpected boundary in direct column")
    cross = .5*np.diff(h[chain])/np.diff(z[chain])
    length = np.diff(np.maximum(cross, sign*star[line]))
    return length @ density[chain[1:-1]]


def check_rays(x, axis, geometry, sigma):
    sample = np.argsort(sigma)[np.linspace(0, len(x)-1, 25, dtype=int)]
    direct = np.array([direct_column(x[i], axis, geometry) for i in sample])
    np.testing.assert_allclose(sigma[sample], direct, rtol=2e-8, atol=1e-5)
    return float(np.max(abs(direct-sigma[sample])))
