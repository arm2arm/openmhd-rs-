"""Audit parent UVIS2 magnitudes against STScI synphot and BC03 against GALAXEV."""
import argparse
import csv
import gzip
import io
from pathlib import Path
import tarfile
from types import SimpleNamespace
import zipfile

from astropy import units as u
from astropy.constants import L_sun, M_sun
import numpy as np
from scipy.integrate import trapezoid
from synphot import Observation, SourceSpectrum, SpectralElement
from synphot.models import Empirical1D
from synphot.units import FLAM

from common import dust, light, provenance, verify, write_json
from inputs import HASHES

BANDS = ("f555w", "f438w", "f336w")
DEPTHS = (0., .3, 1., 5., 20., 35., 50.)
# Reference flux at 10 pc in erg/s/cm^2 for one nominal solar luminosity.
F10 = (L_sun / (4 * np.pi * (10 * u.pc)**2)).to_value(u.erg / u.s / u.cm**2)


def library(archive, code, z):
    """Read *initial*-mass spectra separately, without light.spectra or its normalization."""
    stem = f"./bc03/models/Padova1994/chabrier/bc2003_hr_m{code}_chab_ssp"
    raw = gzip.decompress(archive.extractfile(stem + ".ised_ASCII.gz").read())
    header, spectra = raw.split(b"\n 6900 ", 1)
    if f"Z={z:g}".encode() not in header:
        raise ValueError(f"{stem} abundance mismatch")
    dates = np.array(header.split()[:222], float)
    if dates[0] != 221 or dates[1] != 0:
        raise ValueError("unexpected age header")
    # Skip each auxiliary vector using its own leading record length.
    vector = np.fromstring(spectra, sep=" ")
    wave = vector[:6900]
    offset = len(wave)
    flux = []
    for _ in dates[1:]:
        if vector[offset] != len(wave):
            raise ValueError("unexpected spectral record")
        flux.append(vector[offset+1:offset+1+len(wave)])
        offset += 1 + len(wave)
        offset += 1 + int(vector[offset])
    mass = np.loadtxt(archive.extractfile(stem + ".4color"))
    johnson = np.loadtxt(archive.extractfile(stem + ".1color"))
    for table in (mass, johnson):
        np.testing.assert_allclose(table[:, 0], np.log10(dates[2:]), rtol=0, atol=1e-6)
    return dates[2:] / 1e9, wave, np.array(flux[1:]), mass, johnson


def vega_standards(path):
    """Data only. GALAXEV identifiers 12,13,14,15 are Buser U,B2,B3,V."""
    with tarfile.open(path) as a:
        vwave, vega = np.loadtxt(a.extractfile("bc03/src/A0V_KURUCZ_92.SED")).T
        text = a.extractfile("bc03/src/filterfrm.res").read().decode("latin-1")
    filters = []
    for idx, label in enumerate(("U", "B2", "B3", "V"), 12):
        name, rows = text.split("#")[idx].split("\n", 1)
        if f"Buser's {label} filter" not in name:
            raise ValueError("unexpected GALAXEV filter")
        filters.append(np.loadtxt(io.StringIO(rows)).T)
    vega *= 10**(-.4 * (.03 - .25 - 4.75)) / trapezoid(vega, vwave)
    return filters, photons(vwave, vega[None], filters)[0]


def photons(wave, flux, filters):
    result = []
    for w, t in filters:
        grid = np.union1d(w, wave[(wave > w[0]) & (wave < w[-1])])
        source = np.stack([np.interp(grid, wave, row) for row in flux])
        result.append(trapezoid(source * grid * np.interp(grid, w, t), grid, axis=1))
    return np.array(result).T


def johnson_residuals(wave, flux, ref, standards):
    filters, vega = standards
    um, b2, b3, vm = (-2.5 * np.log10(photons(wave, flux, filters) / vega)).T
    ub, bv = um - b2, b3 - vm
    # In the original 2003 tables U is reconstructed as V + (B3-V) + (U-B2).
    calculated = np.column_stack((vm + bv + ub, vm + bv, vm, ub, bv))
    return calculated - ref[:, [2, 3, 4, 13, 14]]


def reference_opacity(path):
    # Read the cross section, *not* K_abs. Independently parse the dust mass per H.
    header, rows = path.read_text().split("----------- ------  ------ --------- --------- ------- --------")
    grams = float(header.split("= M_dust per H")[0].split()[-1])
    wavelength, cross = np.loadtxt(io.StringIO(rows), usecols=(0, 3)).T
    keep = (wavelength >= .09) & (wavelength <= 4)
    x, y = np.log10(wavelength[keep][::-1]), np.log10(cross[keep][::-1] / grams)
    if np.any(np.diff(x) <= 0):
        raise ValueError("non-monotone optical table")
    return lambda micron: 10**np.interp(np.log10(micron), x, y)


def throughputs(path):
    result = []
    with zipfile.ZipFile(path) as a:
        for name in BANDS:
            wave, t = np.loadtxt(a.open(f"wfc3_uvis2_{name}.txt")).T
            result.append(SpectralElement(Empirical1D, points=wave * u.AA, lookup_table=t))
    return result


def synphot_mags(wave, flux, bands):
    star = SourceSpectrum(Empirical1D, points=wave * u.AA, lookup_table=flux * FLAM)
    # Use unbinned effstim, retaining native source and bandpass wavelength sets.
    return np.array([Observation(star, band, binset=band.waveset).effstim(u.ABmag).value
                     for band in bands])


def parent_mags(age, abundance, locked, tau, lum, transmission, tag=3):
    now = .5
    disc = SimpleNamespace(z=np.array([abundance]), tag=np.array([tag]), born=np.array([now-age]))
    lnu = lum(np.array([age]), disc.z, np.array([locked]))
    factor = transmission(disc, now, np.array([tau]))
    # Explicit project-side cgs conversion, independent of Astropy's AB equivalencies.
    return -2.5 * np.log10(lnu[0] * factor[0] * 3.828e33 / (4*np.pi*(3.085677581491367e19)**2)) - 48.60


def bracket(x, grid):
    if x <= grid[0]:
        return [(0, 1.)]
    hi = np.searchsorted(grid, x)
    if grid[hi] == x:
        return [(hi, 1.)]
    f = np.log(x/grid[hi-1]) / np.log(grid[hi]/grid[hi-1])
    return [(hi-1, 1-f), (hi, f)]


def run(data, curve, src, dest):
    dest.mkdir(parents=True, exist_ok=True)
    lum = light.model(data)
    opacity = dust.extinction(curve)
    transmission, _ = dust.transmission(data, opacity)
    k = reference_opacity(curve)
    standards = vega_standards(verify(src, HASHES["src.tgz"]))
    bands = throughputs(data / "UVIS.zip")
    inputs = {"mw31.dat": curve, "src.tgz": src, "bc03.tar.gz": data / "bc03.tar.gz",
              "UVIS.zip": data / "UVIS.zip"}
    report = provenance(inputs, ["audit.py", "inputs.py"], ("synphot", "astropy"))
    report["pivots_A"] = {name: b.pivot().to_value(u.AA) for name, b in zip(BANDS, bands)}
    report["kappa_550_cm2_g"] = float(k(.55))
    report["relative_surface_cgs_error"] = float(dust.SURFACE_CGS /
        (M_sun / u.kpc**2).to_value(u.g / u.cm**2) - 1)
    report["relative_kappa_550_error"] = float(opacity(.55)/k(.55) - 1)
    metallicities = np.array([.008, .02, .05])
    templates, vega_rows = [], []
    with tarfile.open(inputs["bc03.tar.gz"]) as archive:
        for z, code in zip(metallicities, (52, 62, 72)):
            age, wave, flux, mass, ref = library(archive, code, z)
            if templates:
                np.testing.assert_array_equal(age, ages)
                np.testing.assert_array_equal(wave, waves)
            ages, waves = age, wave
            residual = johnson_residuals(wave, flux, ref, standards)
            vega_rows.extend((z, time, *d) for time, d in zip(age, residual))
            templates.append((flux, mass))
    with (dest / "johnson.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["Z", "age_Gyr", "d_U", "d_B", "d_V", "d_UB", "d_BV"])
        writer.writerows(vega_rows)
    report["johnson_max_abs_mag"] = dict(zip(("U", "B", "V", "U-B", "B-V"),
                                               np.max(np.abs(np.array(vega_rows)[:, 2:]), axis=0)))
    report["johnson_worst_V_row"] = list(max(vega_rows, key=lambda row: abs(row[4])))
    report["max_mass_budget_error_Msun"] = float(max(
        np.max(np.abs(m[:, 6] + m[:, 7] - m[:, 8])) for _, m in templates))
    # BC03 spans far beyond the nonzero response. Extend only the zero-throughput tails.
    extinction = k(waves / 1e4) / k(.55)
    # Separate diagnostic: extinguish the interpolated intrinsic spectrum on every
    # throughput knot as well. This changes the sampling of dust, particularly in leaks.
    knots = np.unique(np.concatenate([waves, *(b.waveset.to_value(u.AA) for b in bands)]))
    refined = k(knots / 1e4) / k(.55)
    targets = [.000126, .003, .01, .1, .5, 1., 5., 10., 20.]
    sample = [ages[np.argmin(abs(ages-t))] for t in targets]
    tasks = [(age, z, templates[j][1][i, 6], 3) for j, z in enumerate(metallicities)
             for i, age in enumerate(ages) if age in sample]
    tasks.extend([(0., .012, 1., 3), (.0173, .035, 625000., 3),
                  (5.5, .012, 625000., 1), (10.5, .029, 160000., 2)])
    rows = []
    mass_err = []
    for age, z, locked, tag in tasks:
        for tau in DEPTHS:
            expected = np.zeros(3)
            resolved = np.zeros(3)
            for i, a in bracket(age, ages):
                for j, b in bracket(z, metallicities):
                    sed, mass = templates[j]
                    flam = sed[i] * F10 * (locked / mass[i, 6])
                    expected += a * b * synphot_mags(waves, flam * np.exp(-tau * extinction), bands)
                    sampled = np.interp(knots, waves, flam) * np.exp(-tau * refined)
                    resolved += a * b * synphot_mags(knots, sampled, bands)
            measured = parent_mags(age, z, locked, tau, lum, transmission, tag)
            twice = parent_mags(age, z, locked*2, tau, lum, transmission, tag)
            mass_err.extend(abs(twice-measured + 2.5*np.log10(2)))
            for name, m, ref, fine in zip(BANDS, measured, expected, resolved):
                rows.append((age, z, tag, locked, tau, name, m, ref, m-ref, fine, m-fine))
    with (dest / "uvis.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["age_Gyr", "Z", "tag", "locked_Msun", "tau550", "filter",
                         "parent_AB", "synphot_AB", "delta_mag", "refined_AB", "delta_refined_mag"])
        writer.writerows(rows)
    report["doubling_max_abs_mag_error"] = max(mass_err)
    report["uvis_rows"] = len(rows)
    for label, column in (("native", 8), ("refined", 10)):
        report[label] = dict(
            max_abs_mag_by_tau={str(tau): max(abs(r[column]) for r in rows if r[4] == tau)
                                for tau in DEPTHS},
            worst_row=list(max(rows, key=lambda row: abs(row[column]))),
            max_abs_colour_mag=float(np.max(np.abs(np.diff(
                np.array([r[column] for r in rows]).reshape(-1, 3), axis=1)))))
    write_json(dest / "audit.json", report)
    print(report["native"], report["refined"], report["johnson_max_abs_mag"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("data", "curve", "src", "dest"):
        parser.add_argument(arg, type=Path)
    run(**vars(parser.parse_args()))
