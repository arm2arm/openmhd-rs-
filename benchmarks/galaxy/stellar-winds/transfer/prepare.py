"""Reduce one archived 500 Myr disc to a standalone equal-energy packet scene."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import sys
import tarfile
import tempfile
import zipfile

import numpy as np
import scipy
from scipy.spatial import ConvexHull, Voronoi, cKDTree

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent
sys.path.insert(0, str(PARENT))
import light
import sightlines
from dust import DRAINE, SURFACE_CGS
from movie_columns import velocities
from starlight import project

NIR = 256
C_MICRON = light.C * 1e-4
VIEWS = ("face", "edge")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def optics(path):
    if digest(path) != DRAINE:
        raise ValueError("unrecognized dust table")
    w, albedo, g, cross = np.loadtxt(path, skiprows=80, usecols=(0, 1, 2, 3))[::-1].T
    # Ignore the non-monotone X-ray portion and use the same mass as dust.py.
    keep = w >= .08
    x = np.log(w[keep])
    if not np.all(np.diff(x) > 0):
        raise ValueError("non-monotone dust wavelengths")

    def at(micron):
        y = np.log(micron)
        if not (np.isfinite(y).all() and y.min() >= x[0] and y.max() <= x[-1]):
            raise ValueError("dust wavelengths out of range")
        k = np.exp(np.interp(y, x, np.log(cross[keep]/1.398e-26)))
        a, cosine = (np.interp(y, x, v[keep]) for v in (albedo, g))
        if not ((k > 0) & (a >= 0) & (a <= 1) & (abs(cosine) < 1)).all():
            raise ValueError("invalid optical coefficients")
        return np.column_stack((k, a, cosine))

    return at


def bracket(grid, value):
    if not (np.isfinite(value).all() and value.min() >= grid[0] and value.max() <= grid[-1]):
        raise ValueError("stellar populations outside the model")
    j = np.clip(np.searchsorted(grid, value), 1, len(grid)-1)
    f = np.log(value/grid[j-1])/np.log(grid[j]/grid[j-1])
    return ((j-1, 1-f), (j, f))


def trapezoid(wave):
    return .5*(np.r_[0., np.diff(wave)] + np.r_[np.diff(wave), 0.])


def bc03(directory, age, z, mass, info):
    """Use linear mixtures of SSP *power* in log age and Z for every wavelength."""
    archive = directory/"bc03.tar.gz"
    uvis = directory/"UVIS.zip"
    if digest(archive) != light.BC03 or digest(uvis) != light.UVIS:
        raise ValueError("unrecognized photometry archives")
    info["sha256"].update({"bc03.tar.gz": light.BC03, "UVIS.zip": light.UVIS})
    flux = []
    with tarfile.open(archive) as models, zipfile.ZipFile(uvis) as filters:
        for i, metal in enumerate(light.Z_GRID):
            time, w, sed = light.spectra(models, 52+10*i, metal)
            if i == 0:
                ages, full = time, w
                response = light.bands(full, filters)
            np.testing.assert_array_equal(time, ages)
            np.testing.assert_array_equal(w, full)
            flux.append(sed)
    iz = bracket(np.asarray(light.Z_GRID), z)
    ia = bracket(ages, np.maximum(ages[0], age*1e9))
    ids = np.stack([i*len(ages)+j for i, _ in iz for j, _ in ia], axis=1)
    scale = mass[:, None]*np.stack([f*g for _, f in iz for _, g in ia], axis=1)
    used, index = np.unique(ids.ravel(), return_inverse=True)
    index = index.reshape(ids.shape)
    sed = np.concatenate(flux)[used]
    # Insert 912 A on the native piecewise-linear SED. No more knots are
    # needed because the omitted frequencies have zero filter response.
    j = np.searchsorted(full, 912.)
    if response[:j].any():
        raise ValueError("photometry outside transfer interval")
    cut = sed[:, j-1] + (sed[:, j]-sed[:, j-1])*(912.-full[j-1])/(full[j]-full[j-1])
    wave = np.r_[912., full[j:]]
    delta = trapezoid(wave)
    power = np.column_stack((cut, sed[:, j:]))*delta
    band = np.vstack((np.zeros(3), response[j:]))/delta[:, None]
    weights = np.bincount(index.ravel(), scale.ravel(), minlength=len(used))
    info.update(model="BC03-Padova1994-Chabrier-linear-SED",
                full_bc03_lsun=float(weights @ (sed @ trapezoid(full))),
                below_912A_lsun=float(weights @ (np.column_stack((sed[:, :j], cut))
                                                @ trapezoid(np.r_[full[:j], 912.]))))
    return wave, power, band, index, scale


def populations(file, ids, info):
    """The NPZ contract also permits line powers and compressed template mixtures."""
    with np.load(file, allow_pickle=False) as data:
        np.testing.assert_array_equal(data["ids"], ids)
        info.update(model="custom-spectral-powers")
        info["sha256"]["sources.npz"] = digest(file)
        return tuple(data[k] for k in ("wave_A", "power_lsun", "band_per_power",
                                       "template_index", "scale"))


def assemble(source, count, at, info):
    wave, power, band, index, scale = source
    if not (wave.ndim == 1 and power.ndim == 2 and power.shape[1] == len(wave)
            and band.shape == (len(wave), 3) and np.issubdtype(index.dtype, np.integer)
            and index.ndim == 2 and index.shape == scale.shape and len(index) == count
            and np.all((index >= 0) & (index < len(power))) and np.all(np.diff(wave) > 0)
            and wave[0] >= 912. and wave[-1] <= 1.6e6
            and all(np.isfinite(a).all() and (a >= 0).all() for a in (power, band, scale))):
        raise ValueError("invalid stellar spectra or assignments")
    op = np.column_stack((at(wave*1e-4), band))
    sed = np.cumsum(power, axis=1, dtype=np.float64)
    luminosity = scale*sed[index, -1]
    row, slot = np.nonzero(luminosity)
    links = np.column_stack((row, index[row, slot]))
    cdf = np.cumsum(luminosity[row, slot], dtype=np.float64)
    if not len(cdf) or not np.isfinite(cdf[-1]) or cdf[-1] <= 0:
        raise ValueError("empty or nonfinite emission")
    info.update(stellar_lsun=float(cdf[-1]), source_nodes=len(wave), templates=len(power),
                wavelength_A=[float(wave[0]), float(wave[-1])])
    if "full_bc03_lsun" in info:
        np.testing.assert_allclose(cdf[-1]+info["below_912A_lsun"], info["full_bc03_lsun"],
                                   rtol=2e-10, atol=0)
    return links, cdf, sed, op


def direct(source, op, sigma, at, info):
    """Independent deterministic direct-only quadrature for both apertures."""
    _, power, band, index, scale = source
    k_v = at(np.array([.55]))[0, 0]
    depth = np.linspace(0., np.log1p(50.), 481)
    support = np.any(band > 0, axis=1)
    exponent = np.exp(-op[support, :1]*np.expm1(depth)/k_v)
    table = np.stack([(power[:, support]*w[support]) @ exponent for w in band.T], axis=-1)
    # Linear in transmission (zeros allowed for custom templates).
    mid = .5*(table[:, 2::2] + table[:, :-1:2])
    err = np.abs(mid-table[:, 1::2])
    info["coarse_grid_max_absolute_fraction_of_intrinsic"] = float(
        np.max(np.divide(err, table[:, :1], out=np.zeros_like(err), where=table[:, :1]>0)))
    maps = []
    for column in (np.zeros(len(index)), *sigma):
        x = np.log1p(k_v*column)/depth[-1]*(len(depth)-1)
        if not ((x >= 0) & (x <= len(depth)-1)).all():
            raise ValueError("direct quadrature needs a larger column range")
        lo = np.minimum(x.astype(int), len(depth)-2)
        f = (x-lo)[:, None, None]
        flux = (1-f)*table[index, lo[:, None]] + f*table[index, lo[:, None]+1]
        maps.append(np.sum(flux*scale[:, :, None], axis=1))
    return maps


def prepare(root, dest, case, custom=None):
    dest.mkdir(parents=True, exist_ok=False)
    frames = root / case / "frames"
    with tempfile.TemporaryDirectory(dir=dest) as scratch:
        (Path(scratch)/case).symlink_to(frames.resolve(), target_is_directory=True)
        path, (t, gas, star) = sightlines.inputs(Path(scratch), case)
        path = path.resolve()
    end, tag, x, mass, z, born = light.catalogue(path)
    ids, _ = velocities(path)
    if end != .5 or abs(end-t)>1e-12:
        raise ValueError("expected 500 Myr")
    np.testing.assert_array_equal(star[:, 3], mass[tag != 2].astype("<f4"))
    np.testing.assert_array_equal(star[:, 4], born[tag != 2].astype("<f4"))
    mesh, info = sightlines.geometry(path, gas)
    sites, density, dusty = mesh
    lower = np.min([c[2] for c in dusty], axis=0)-1e-6
    upper = np.max([c[3] for c in dusty], axis=0)+1e-6
    info["dust_bounds_kpc"] = [lower.tolist(), upper.tolist()]
    tess = Voronoi(sites)
    volume = np.zeros(len(sites))
    for j in np.flatnonzero(density):
        volume[j] = ConvexHull(tess.vertices[tess.regions[tess.point_region[j]]]).volume
    mdust = volume*density
    np.testing.assert_allclose(mdust.sum(), info["dust_msun"], rtol=1e-12)
    start = cKDTree(sites).query(x)[1]
    pairs = tess.ridge_points
    adj = np.concatenate((pairs, pairs[:, ::-1]))
    adj = adj[np.lexsort((adj[:, 1],adj[:, 0]))]
    offset = np.r_[0, np.cumsum(np.bincount(adj[:, 0], minlength=len(sites)))]
    columns = np.stack([sightlines.column(x, axis, mesh) for axis in (1, 2)])
    sigma = columns*SURFACE_CGS
    curve = root/"dust/inputs/mw31.dat"
    at = optics(curve)
    info.update(case=case, stars=len(ids), time_gyr=t,
                sha256={"restart.bin": digest(path), "frame-0100.bin": digest(frames/"frame-0100.bin"),
                        "mw31.dat": DRAINE},
                versions=dict(python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__))
    age = np.where(tag == 3, t-born, t+np.where(tag == 2, 10., 5.))
    if age.min() < -1e-7:
        raise ValueError("negative stellar age")
    source = (populations(custom, ids, info) if custom else
              bc03(root/"photometry", age, z, mass, info))
    links, cdf, sed, op = assemble(source, len(x), at, info)
    edges = np.geomspace(1., 1.e4, NIR+1)
    midpoint = np.sqrt(edges[1:]*edges[:-1])
    nu, dnu = C_MICRON/midpoint, -np.diff(C_MICRON/edges)
    thermal = np.column_stack((at(midpoint), np.zeros((NIR, 3))))
    with (dest/"scene.bin").open("xb") as f:
        def put(a, fmt="<f8"):
            np.asarray(a, dtype=fmt, order="C").tofile(f)
        put([314160, NIR, len(sites), len(x), *sed.shape, len(links)], "<i4")
        put([lower, upper])
        put(np.column_stack((sites, density*SURFACE_CGS, mdust)))
        put(offset, "<i4")
        put(adj[:, 1], "<i4")
        put(np.column_stack((x, sigma.T)))
        put(start, "<i4")
        put(links, "<i4")
        for a in (cdf, sed, op, thermal, nu, dnu):
            put(a)
    info["sha256"]["scene.bin"] = digest(dest/"scene.bin")
    np.savez(dest/"mesh.npz", sites=sites, mdust=mdust, nu=nu, dnu=dnu,
             k_abs=thermal[:, 0]*(1-thermal[:, 1]), edges_um=edges)
    info["sha256"]["mesh.npz"] = digest(dest/"mesh.npz")
    intrinsic, *beams = direct(source, op, sigma, at, info)
    for axis, (view, beam) in enumerate(zip(VIEWS, beams), start=1):
        height = 2400 if axis == 1 else 800
        def image(flux):
            raw = project(x, flux, 2400, height, 30, axis)
            return raw.reshape(height//20, 20, 120, 20, 3).mean(axis=(1,3), dtype=np.float64)
        fn = view+".npz"
        np.savez(dest/fn, intrinsic=image(intrinsic), direct=image(beam))
        info["sha256"][fn] = digest(dest/fn)
    (dest/"input.json").write_text(json.dumps(info, indent=2, allow_nan=False)+"\n")
    print(case, info, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("case", choices=("kinetic","thermal"))
    parser.add_argument("--sources", type=Path)
    args = parser.parse_args()
    prepare(args.root, args.output/args.case, args.case, args.sources)
