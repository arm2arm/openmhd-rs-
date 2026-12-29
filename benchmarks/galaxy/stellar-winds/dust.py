#!/usr/bin/env python3
"""Render direct stellar light through the gas cells. See DUST.md."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tarfile
import zipfile

import numpy as np
from scipy.interpolate import RegularGridInterpolator

import light
from measure import CASES
from sightlines import inputs, geometry, column, check_rays, DUST_FRACTION, MAX_K
from starlight import project, display, plate

DRAINE = "b56680cc38b85f051f20c4405303e8c480cc9bec714fd5ba722a257a40ae840c"
SURFACE_CGS = (1.3271244e20/6.67430e-11)*1.e3 / (3.085677581491367e21)**2
VIEWS = ((1, "face", "+z", 2400), (2, "edge", "-y", 800))


def extinction(path):
    if sha256(path.read_bytes()).hexdigest() != DRAINE:
        raise ValueError("unexpected optical data")
    wave, cross = np.loadtxt(path, skiprows=80, usecols=(0, 3)).T
    # The table includes unsorted X-ray entries. Select the optical and UV
    # range bracketing all the nonzero WFC3 response weights.
    use = (wave > .1) & (wave < 2.)
    w = wave[use][::-1]
    k = cross[use][::-1]/1.398e-26  # cm^2 per gram of dust
    if not (np.all(np.diff(w) > 0) and np.all(k > 0)):
        raise ValueError("invalid extinction table")

    def opacity(micron):
        if np.min(micron) < w[0] or np.max(micron) > w[-1]:
            raise ValueError("extinction table does not cover the filter")
        return np.exp(np.interp(np.log(micron), np.log(w), np.log(k)))
    return opacity


def transmission(directory, opacity, *, extended=False):
    """Integrate attenuated SSP spectra over each complete photon response."""
    # The fivefold thermal disc reaches beyond the original optical grid.
    # Preserve every existing node and integrate the extra band weights
    # separately so the original matrix products keep their exact shape.
    blocks = [np.linspace(0, np.log1p(50.), 481)]
    if extended:
        blocks.append(np.linspace(np.log1p(50.), np.log1p(250.), 1201)[1:])
    depth = np.concatenate(blocks)
    grids = []
    with tarfile.open(directory/"bc03.tar.gz") as archive, zipfile.ZipFile(directory/"UVIS.zip") as filters:
        for i, z in enumerate(light.Z_GRID):
            time, wave, sed = light.spectra(archive, 52+i*10, z)
            if i == 0:
                ages, wavelength = time, wave
                weights = light.bands(wave, filters)
                support = np.any(weights > 0, axis=1)
                k = opacity(wave[support]*1.e-4)/opacity(.55)
                atten = [np.exp(-k[:, None]*np.expm1(block)) for block in blocks]
            np.testing.assert_array_equal(wave, wavelength)
            np.testing.assert_array_equal(time, ages)
            band_blocks = [np.stack([sed[:, support] @ (a*w[support, None])
                                     for w in weights.T], axis=-1) for a in atten]
            grid = np.concatenate(band_blocks, axis=1)
            np.testing.assert_allclose(grid[:, 0], sed @ weights, rtol=5.e-13, atol=0)
            if not (np.all(grid > 0) and np.all(np.diff(grid, axis=1) < 0)):
                raise ValueError("band light must decrease with column")
            grids.append(np.log(grid/grid[:, :1, :]))
    table = np.array(grids)
    # Verify the optical-depth interpolation against the omitted midpoints.
    coarse = table[:, :, ::2]
    err = np.max(abs(table[:, :, 1::2] - .5*(coarse[:, :, 1:]+coarse[:, :, :-1])))
    if err > .003:
        raise ValueError(f"refine the depth grid, maximum log-transmission error {err}")
    interp = RegularGridInterpolator((np.log(light.Z_GRID), np.log(ages), depth), table)

    def evaluate(disc, time, tau):
        age = np.where(disc.tag == 3, time - disc.born, time + np.where(disc.tag == 2, 10., 5.))
        return np.exp(interp((np.log(disc.z), np.log(np.maximum(ages[0], age*1.e9)), np.log1p(tau))))
    return evaluate, float(err)


def render(root, case, original, dest, luminosity, attenuate, k_v):
    path, (time, gas, star) = inputs(root, case)
    disc = light.Disc(path, luminosity)
    x, intrinsic = disc.at(time, star, bulge=True)
    mesh, info = geometry(path, gas)
    info.update(stellar_groups=len(x), views={})
    print(case, info, flush=True)
    for axis, view, eye, height in VIEWS:
        stem = f"{case}-{view}"
        sigma = column(x, axis, mesh)
        difference = check_rays(x, axis, mesh, sigma)
        tau = sigma * SURFACE_CGS * k_v
        factor = attenuate(disc, time, tau)
        np.testing.assert_array_equal(factor[tau == 0], 1.)
        if not (np.all(factor > 0) and np.all(factor <= 1)):
            raise ValueError("unphysical direct transmission")
        raw = project(x, intrinsic*factor, 2400, height, 30, axis)
        with np.load(original / (stem + ".npz")) as before:
            baseline = before["lnu_per_kpc2"]
            np.testing.assert_array_equal(before["bands"], light.BANDS)
            np.testing.assert_array_equal(baseline, project(x, intrinsic, 2400, height, 30, axis))
        if not (np.all(raw >= 0) and np.isfinite(raw).all() and np.all(raw <= baseline)):
            raise ValueError("invalid direct light image")
        totals = raw.sum(axis=(0, 1), dtype=np.float64)
        ratio = totals / baseline.sum(axis=(0, 1), dtype=np.float64)
        info["views"][view] = dict(observer=eye, tau_550_max=float(tau.max()),
                                  max_column_check_msun_kpc2=difference,
                                  transmitted=ratio.tolist(),
                                  attenuation_mag=(-2.5*np.log10(ratio)).tolist())
        print(stem, info["views"][view], flush=True)
        np.savez_compressed(dest/(stem+".npz"), lnu_per_kpc2=raw, bands=light.BANDS,
                            kpc_per_pixel=30/2400, time_gyr=time, dust=True, observer=eye)
        display(raw).save(dest/(stem+".png"))
    return info


def main(root, data, curve, original, dest):
    if dest.resolve() == original.resolve():
        raise ValueError("keep the unattenuated images in a separate directory")
    dest.mkdir(parents=True, exist_ok=True)
    luminosity = light.model(data)  # checks the two public archives
    opacity = extinction(curve)
    k_v = float(opacity(.55))
    attenuate, err = transmission(data, opacity)
    stats = dict(dust_to_metals=DUST_FRACTION, temperature_cut_K=MAX_K, rv=3.1,
                 curve_sha256=DRAINE, kappa_550_cm2_g=k_v, filters=list(light.BANDS),
                 coarse_grid_max_log_error=err, cases={})
    for case in CASES:
        stats["cases"][case] = render(root, case, original, dest, luminosity, attenuate, k_v)
    plate(dest, dust=True).save(dest/"stars.png")
    (dest/"dust.json").write_text(json.dumps(stats, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
