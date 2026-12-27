#!/usr/bin/env python3
"""Independent, bounded REANA cases. Each invocation runs one case."""
import argparse
import json
from pathlib import Path
import tempfile
import zipfile

from astropy.io import fits
import numpy as np
from scipy.integrate import trapezoid

from camera import Exposure, Field, projection_axis
from observe import observe, read_map
from response import (BANDS, EE_FILE, SCALE, aperture_table, calibrate, centred_psf,
                      fit_profile, response_matrix)


def photometry(cal):
    # STScI UVIS2 infinite aperture values, external to the filter archive.
    reference = (25.796, 24.834, 24.719)
    pivots = (5307.91212, 4325.14320, 3354.65571)
    out = {}
    with zipfile.ZipFile(cal / "UVIS.zip") as archive:
        for i, r in enumerate(calibrate(cal)):
            with archive.open(f"wfc3_uvis2_{r.band}.txt") as member:
                wave, t = np.loadtxt(member).T
            # Explicitly count photons of a flat 1 microJy spectrum in wavelength space.
            flam = 1e-29 * 2.99792458e18 / wave**2
            ephoton = 6.62607015e-27 * 2.99792458e18 / wave
            # Use SYNPHOT's specified HST area in both conventions. Using the
            # ideal 120 cm radius changes the rate by 1.14e-9 (first run).
            rate = 45238.93416 * trapezoid(flam * t / ephoton, wave)
            np.testing.assert_allclose(rate, r.rate_per_fnu * 1e-29, rtol=2e-10)
            # An independently chosen luminosity that delivers 1 microJy at 75 Mpc.
            lnu = 1e-29 * 4 * np.pi * (75e6 * 3.085677581491367e18)**2 / 3.828e33
            np.testing.assert_allclose(lnu * r.rate_per_lnu(75.), rate, rtol=2e-10)
            np.testing.assert_allclose(r.pivot, pivots[i], rtol=0, atol=1e-4)
            np.testing.assert_allclose(r.ab_zp, reference[i], rtol=0, atol=.01)
            np.testing.assert_allclose(r.rate_per_lnu(25) / r.rate_per_lnu(100), 16)
            out[r.band] = dict(pivot_A=r.pivot, zp=r.ab_zp, zp_delta=r.ab_zp - reference[i],
                               rate_1uJy=rate, rate_ratio=rate / (r.rate_per_fnu * 1e-29))
    return out


def aperture(kernel, radius):
    """Independent fractional-pixel aperture by 128-node integration along x."""
    c = len(kernel) // 2
    n = int(np.ceil(radius + 0.5))
    y, x = np.abs(np.mgrid[-n:n+1, -n:n+1])
    pixels = kernel[c-n:c+n+1, c-n:c+n+1]
    full = np.hypot(x + 0.5, y + 0.5) <= radius
    edge = (~full) & (np.hypot(np.maximum(x - 0.5, 0), np.maximum(y - 0.5, 0)) < radius)
    nodes, weights = np.polynomial.legendre.leggauss(128)
    half = np.sqrt(np.maximum(radius**2 - (x[edge, None] + nodes / 2)**2, 0))
    lo = np.maximum(y[edge, None] - 0.5, -half)
    hi = np.minimum(y[edge, None] + 0.5, half)
    return pixels[full].sum() + pixels[edge] @ (np.maximum(hi - lo, 0) @ (weights / 2))


def psf(cal):
    radii, curves = aperture_table(cal / EE_FILE)
    matrix = response_matrix(radii)
    out = {}
    for band in BANDS:
        profile = fit_profile(matrix, curves[band])
        p = centred_psf(profile)
        assert np.all(p >= 0)
        np.testing.assert_allclose(p.sum(), 1, atol=2e-14, rtol=0)
        np.testing.assert_array_equal(p, p[::-1, ::-1])
        energy = np.array([aperture(p, r / SCALE) for r in radii])
        error = np.abs(energy - curves[band])
        assert error.max() < .01, (band, error)
        # Integrate a finite source pixel with the actual projector at a noninteger
        # offset. The entire 8-sigma support of every component fits in this field.
        field = Field(75., 661, 661, (.0012, -.0023))
        image = np.zeros((801, 801))
        image[400, 400] = 1
        spacing = .85 * field.pitch
        projection = field.project(image, spacing, profile)
        ratio = projection.sum() / spacing**2
        np.testing.assert_allclose(ratio, 1, rtol=2e-10)
        out[band] = dict(kernel_sum=p.sum(), finite_pixel_flux_ratio=ratio,
                         ee_max_error=error.max(), held_out_max_error=error[3::4].max(),
                         ee_004_008_016_040_198_600=energy[[0, 1, 3, 9, -2, -1]].tolist(),
                         r50_arcsec=np.interp(.5, energy, radii))
    return out


def sampling(_cal):
    field = Field(75, 12, 9)
    spacing = .75 * field.pitch
    raw = np.arange(12 * 16).reshape(12, 16)
    flux = field.project(raw, spacing)
    ratio = flux.sum() / (spacing**2 * raw.sum())
    np.testing.assert_allclose(ratio, 1, rtol=1e-13)
    # A source centred on a pixel corner splits into four equal quarters.
    grid = Field(75., 4, 4)
    point = np.zeros((5, 5))
    point[2, 2] = 1
    expect = np.zeros((4, 4))
    expect[1:3, 1:3] = .25
    np.testing.assert_allclose(grid.project(point, grid.pitch) / grid.pitch**2, expect)
    # A Gaussian integrated over a square pixel has the same response if that
    # square is partitioned into four constant subcells. Test two distinct widths.
    profile = ((.6, .75), (2., .25))
    coarse = Field(75., 4, 4, (.001, -.003))
    a = coarse.project(point, grid.pitch, profile)
    b = coarse.project(point.repeat(2, 0).repeat(2, 1), grid.pitch / 2, profile)
    np.testing.assert_allclose(a, b, atol=1e-17, rtol=1e-11)
    assert 0 < a.sum() < grid.pitch**2  # physical aperture losses
    coeff = projection_axis(701, 11, 1.13, .315, 40.)
    np.testing.assert_allclose(coeff @ np.ones(701), 1., atol=1e-11, rtol=0)
    # Uniform surface brightness is independent of Euclidean distance.
    levels = []
    for mpc in (50., 100.):
        f = Field(mpc, 5, 5)
        levels.append(f.project(np.ones((100, 100)), spacing, profile) / mpc**2)
    np.testing.assert_allclose(*levels, rtol=1e-11)
    with np.testing.assert_raises(ValueError):
        Field(1., 4097, 42).validate((1000, 1000), .1)
    with np.testing.assert_raises(ValueError):
        Field(100., 12, 9).validate(raw.shape, spacing)
    return dict(noninteger_flux_ratio=ratio, partition_max_abs=float(np.max(np.abs(a-b))),
                cropped_fraction=a.sum() / grid.pitch**2, constant_max_error=float(
                    np.max(np.abs(coeff @ np.ones(701) - 1))))


def noise(_cal):
    obs = Exposure(seconds=120, reads=3, sky=(.02, .02, .02), dark=.004, read_noise=3.2, seed=7)
    out = {}
    for level in (0., .1, 10.):
        source = np.full((1024, 1024), level)
        expected = 360 * level
        theory = 360 * (level + .024) + 3 * 3.2**2
        model, sci, var = obs.observe(source, 0)
        np.testing.assert_allclose(model, expected)
        np.testing.assert_allclose(var, theory)
        np.testing.assert_array_equal(sci, obs.observe(source, 0)[1])
        assert not np.array_equal(sci, obs.observe(source, 1)[1])
        other = Exposure(**{**vars(obs), "seed": 8})
        assert not np.array_equal(sci, other.observe(source, 0)[1])
        if level == 0:
            assert sci.min() < 0
        z = (sci.mean() - expected) / np.sqrt(theory / sci.size)
        variance_ratio = sci.var() / theory
        assert abs(z) < 5 and abs(variance_ratio - 1) < .01, (z, variance_ratio)
        out[str(level)] = dict(mean_error_sigma=z, variance_ratio=variance_ratio)
    return out


def products(cal):
    with tempfile.TemporaryDirectory() as td:
        folder = Path(td)
        source = folder / "test.npz"
        raw = np.zeros((41, 41, 3))
        raw[15, 23] = [1.e-6, 2.e-6, 3.e-6]
        field = Field(75., 31, 31)
        np.savez(source, lnu_per_kpc2=raw, bands=BANDS, kpc_per_pixel=field.pitch,
                 time_gyr=.5, dust=True, observer="-y")
        obs = Exposure(seed=117)
        records = [observe(source, cal, folder / key, "fixture", "edge", field, obs)
                   for key in ("first", "repeat")]
        assert records[0] == records[1]
        for i, band in enumerate(BANDS):
            with fits.open(folder / "first" / f"{band}.fits") as product:
                assert [h.name for h in product] == ["MODEL", "SCI", "VAR", "PSF"]
                assert all(h.verify_checksum() == h.verify_datasum() == 1 for h in product)
                primary = product[0]
                head = primary.header
                assert head["BUNIT"] == "electron" and head["EXPTIME"] == 2400
                assert head["CNAME2"] == "Z" and head["CDELT2"] == .04 and head["CRPIX2"] == 16.
                assert head["FILTER"] == band.upper() and head["DUST"]
                assert np.unravel_index(primary.data.argmax(), (31, 31)) == (20, 18)
                assert product["SCI"].data.min() < 0
                assert product["VAR"].header["BUNIT"] == "electron2"
                np.testing.assert_allclose(product["VAR"].data, primary.data
                                           + (obs.sky[i] + obs.dark) * 2400 + 4 * obs.read_noise**2)
                np.testing.assert_allclose(product["PSF"].data.sum(), 1., rtol=1e-12)
                # Independent cgs conversion with the FITS calibration.
                fnu = raw[15, 23, i] * field.pitch**2 * 3.828e33 / (
                    4 * np.pi * (75e6 * 3.085677581491367e18)**2)
                assert .85 < primary.data.sum() / (fnu * 1e23 * 2400 / head["PHOTFNU"]) < 1
        with np.testing.assert_raises(ValueError):
            read_map(source, "face")
        np.savez(source, lnu_per_kpc2=raw, bands=BANDS[::-1])
        with np.testing.assert_raises(ValueError):
            read_map(source, "face")
        np.savez(source, lnu_per_kpc2=-raw)
        with np.testing.assert_raises(ValueError):
            read_map(source, "face")
        return {key: value["sha256"] for key, value in records[0]["bands"].items()}


CASES = {f.__name__: f for f in (photometry, psf, sampling, noise, products)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("calibration", type=Path)
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("run without -O")
    print(json.dumps(CASES[args.case](args.calibration), allow_nan=False))
