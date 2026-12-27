"""Measure matched optical colours for NGC 3184 and the two 500 Myr discs."""
import argparse
import csv
import json
from pathlib import Path
import tarfile

import numpy as np
from scipy.integrate import trapezoid
from scipy.interpolate import RegularGridInterpolator
from scipy.ndimage import gaussian_filter, map_coordinates

from common import WIND, dust, light, provenance, sightlines, starlight, verify, write_json
from inputs import HASHES

# Muñoz-Mateos et al. (2009), Tables 1 and 3. Walter et al. (2008), Fig. 33.
Q = 6.9 / 7.4
KPC_PER_ARCSEC = 8600 * np.pi / (180 * 3600)
REDSHIFT = 593.3 / 299792.458
FWHM_ARCSEC = 1.4
NPIX, SIDE = 1600, 20.  # 12.5 pc pixels, >1.9 kpc margin
RADII = np.arange(6, 193, 6)
CASES = ("kinetic", "thermal")


def sdss_grid(wave, sed, band, opacity, tau, redshift=REDSHIFT):
    """Observer-frame Lnu proxy per locked Msun. sed is rest-frame Lsun/Angstrom."""
    w, t = band
    if not (np.all(np.diff(w) > 0) and np.all(t >= 0) and t[0] == t[-1] == 0):
        raise ValueError("invalid SDSS response")
    shifted = wave * (1 + redshift)
    if shifted[0] > w[0] or shifted[-1] < w[-1]:
        raise ValueError("SED does not cover band")
    grid = np.union1d(w, shifted[(shifted > w[0]) & (shifted < w[-1])])
    response = np.interp(grid, w, t)
    # L_lambda d_lambda is invariant under the change of wavelength variable.
    source = np.stack([np.interp(grid, shifted, row) for row in sed]) / (1 + redshift)
    ratio = opacity(grid / (1 + redshift) / 1e4) / opacity(.55)
    kernel = grid * response * np.exp(-np.outer(tau, ratio))
    kernel /= light.C * trapezoid(response / grid, grid)
    # Apply the interval trapezoids in matrix form to avoid an age x tau x wavelength cube.
    intervals = np.diff(grid) / 2
    return ((source[:, 1:] * intervals) @ kernel[:, 1:].T +
            (source[:, :-1] * intervals) @ kernel[:, :-1].T)


def sdss_library(archive, curve, filters):
    opacity = dust.extinction(curve)
    axis = np.linspace(0, np.log1p(50.), 481)
    table = []
    with tarfile.open(verify(archive, light.BC03)) as a:
        for i, z in enumerate(light.Z_GRID):
            time, wave, sed = light.spectra(a, 52+10*i, z)
            if i == 0:
                ages = time
            np.testing.assert_array_equal(time, ages)
            table.append(np.stack([sdss_grid(wave, sed, band, opacity, np.expm1(axis))
                                   for band in filters], axis=-1))
    table = np.array(table)
    if not (np.isfinite(table).all() and (table > 0).all() and (np.diff(table, axis=2) < 0).all()):
        raise ValueError("invalid SDSS transmission")
    grid = RegularGridInterpolator((np.log(light.Z_GRID), np.log(ages), axis), np.log(table))

    def luminosity(age, z, mass, column):
        tau = opacity(.55) * dust.SURFACE_CGS * column
        if not (np.all(age >= -1.e-7) and np.all(mass > 0) and np.all(tau >= 0)):
            raise ValueError("invalid age, mass or column")
        value = grid((np.log(z), np.log(np.maximum(age * 1e9, ages[0])), np.log1p(tau)))
        return mass[:, None] * np.exp(value), float(tau.max())

    return luminosity


def inclined(positions, mesh, q=Q):
    """Rotate stars, sites, bisectors and conservative search boxes into the camera frame."""
    s = np.sqrt(1 - q*q)
    rotation = np.array([[1., 0., 0.], [0., q, s], [0., -s, q]])
    sites, density, cells = mesh
    rotated = []
    for i, d, lo, hi in cells:
        center = ((hi + lo) / 2) @ rotation
        half = ((hi - lo) / 2) @ abs(rotation)
        rotated.append((i, d @ rotation, center - half, center + half))
    return positions @ rotation, (sites @ rotation, density, rotated)


def isophotes(image, radii, q, scale, samples=4096):
    """Mean intensity around each ellipse, uniform in eccentric anomaly."""
    h, w, _ = image.shape
    theta = np.arange(samples) * 2 * np.pi / samples
    x = (w-1)/2 + np.outer(radii/scale, np.cos(theta))
    y = (h-1)/2 - np.outer(q*radii/scale, np.sin(theta))
    if x.min() < 0 or y.min() < 0 or x.max() > w-1 or y.max() > h-1:
        raise ValueError("isophote outside image")
    return np.column_stack([map_coordinates(band, [y, x], order=1, output=float).mean(axis=1)
                            for band in np.moveaxis(image, 2, 0)])


def measure_model(root, case, luminosity, files):
    folder = root / case
    if (folder / "frames").is_dir():
        folder = folder / "frames"
    record = json.loads((WIND / "evidence.json").read_text())["cases"][case]
    index = WIND / record["frame_index"]
    path = verify(folder / "restart.bin", record["restart_sha256"])
    frame = verify(folder / "frame-0100.bin", index.read_text().splitlines()[-1].split("\t")[-1])
    files.update({f"{case}/{f.name}": f for f in (path, frame, index)})
    t, gas, star = sightlines.picture(frame)
    end, tag, positions, mass, z, born = light.catalogue(path)
    if abs(t - .5) > 1e-12 or abs(t - end) > 1e-12:
        raise ValueError("expected matched 500 Myr checkpoints")
    np.testing.assert_array_equal(mass[tag != 2].astype("f4"), star[:, 3])
    np.testing.assert_array_equal(born[tag != 2].astype("f4"), star[:, 4])
    np.testing.assert_allclose(positions[tag != 2], star[:, :3], rtol=2e-7, atol=2e-9)
    mesh, info = sightlines.geometry(path, gas)
    x, camera = inclined(positions, mesh)
    column = sightlines.column(x, 1, camera)
    info["max_column_check_Msun_kpc2"] = sightlines.check_rays(x, 1, camera, column)
    age = np.where(tag == 3, t-born, t+np.where(tag == 2, 10., 5.))
    info["stars"] = len(age)
    profiles = {}
    for stage, sigma in (("direct", column), ("intrinsic", np.zeros_like(column))):
        flux, tau_max = luminosity(age, z, mass, sigma)
        if stage == "direct":
            info["tau550_max"] = tau_max
        image = starlight.project(x, flux, NPIX, NPIX, SIDE, 1)
        psf = FWHM_ARCSEC * KPC_PER_ARCSEC / np.sqrt(8*np.log(2)) * NPIX / SIDE
        image = gaussian_filter(image, (psf, psf, 0.), mode="constant")
        profiles[f"{case}_{stage}"] = isophotes(image, RADII * KPC_PER_ARCSEC, Q, SIDE / NPIX)
    return profiles, info


def area_weights(radius, q):
    """Integrate 2 pi q R I(R) dR exactly between samples for piecewise linear I."""
    width = np.diff(radius)
    if not (np.all(width > 0) and radius[0] >= 0 and 0 < q <= 1):
        raise ValueError("invalid elliptical aperture")
    weight = np.zeros(len(radius))
    weight[:-1] += width * (2*radius[:-1] + radius[1:]) / 6
    weight[1:] += width * (radius[:-1] + 2*radius[1:]) / 6
    return 2 * np.pi * q * weight


def colours(flux):
    if not (np.all(flux > 0) and np.isfinite(flux).all()):
        raise ValueError("colours require positive finite intensities")
    return 2.5 * np.diff(np.log10(flux), axis=-1)


def metrics(profile, errors=None):
    weight = area_weights(RADII, Q)
    integrated = weight @ profile
    fit = RADII >= 24
    r = RADII[fit] * KPC_PER_ARCSEC
    slope = (r - r.mean()) / np.sum((r - r.mean())**2)
    result = dict(colours_mag=colours(integrated).tolist(),
                  gradient_mag_kpc=(slope @ colours(profile)[fit]).tolist())
    if errors is not None:
        # First-order propagation assuming independent annuli and passbands.
        fractional = profile * weight[:, None] / integrated
        variance = np.sum((errors * fractional)**2, axis=0)
        result["colour_error_mag"] = np.sqrt(variance[1:] + variance[:-1]).tolist()
        var = errors[:, :-1]**2 + errors[:, 1:]**2
        result["gradient_error_mag_kpc"] = np.sqrt((slope**2) @ var[fit]).tolist()
    return result


def figure(dest, profile, errors):
    import matplotlib.pyplot as plt

    fig, panels = plt.subplots(2, 1, sharex=True, figsize=(8.6, 6.8))
    radii = RADII * KPC_PER_ARCSEC
    for i, ax in enumerate(panels):
        observed = colours(profile["NGC3184"])[:, i]
        ax.errorbar(radii, observed, yerr=np.hypot(errors[:, i], errors[:, i+1]),
                    fmt="o", ms=4, lw=1, capsize=2, color="#242838", label="NGC 3184")
        for case, label, colour in (("kinetic", "Kinetic", "#007178"),
                                    ("thermal", "Thermal", "#bb4a19")):
            ax.plot(radii, colours(profile[f"{case}_direct"])[:, i], lw=2, color=colour,
                    label=label)
            ax.plot(radii, colours(profile[f"{case}_intrinsic"])[:, i], lw=1.3, ls="--",
                    alpha=.75, color=colour)
        ax.set_ylabel(("g − r", "r − i")[i] + "  (AB mag)")
        ax.grid(axis="y", alpha=.28)
        ax.spines[["top", "right"]].set_visible(False)
    panels[1].set_xlabel("Semimajor axis  (kpc)")
    handles, labels = panels[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", ncol=3, frameon=False, bbox_to_anchor=(.98, .983))
    fig.text(.09, .932, "SDSS colours at 500 Myr", weight="bold", fontsize=14)
    fig.text(.09, .894, "Solid curves include internal extinction. Dashed curves show unattenuated starlight.")
    fig.text(.09, .025, "NGC 3184 from Muñoz-Mateos et al. (2009), Table 3 via CDS. Bars exclude calibration error.",
             fontsize=9, color="#404557")
    fig.subplots_adjust(left=.11, right=.97, top=.855, bottom=.13, hspace=.13)
    fig.savefig(dest / "profiles.png", dpi=180)
    plt.close(fig)


def run(runs, archive, curve, references, dest):
    dest.mkdir(parents=True, exist_ok=True)
    files = {f: verify(references / f, h) for f, h in HASHES.items() if f != "src.tgz"}
    files.update({"bc03.tar.gz": archive, "mw31.dat": curve, "evidence.json": WIND / "evidence.json"})
    data = np.loadtxt(files["ngc3184.csv"], delimiter=",", usecols=range(1, 8))
    np.testing.assert_array_equal(data[:, 0], RADII)
    profile = {"NGC3184": 10**(-.4 * data[:, 1::2])}
    errors = data[:, 2::2]
    filters = [np.loadtxt(files[b + ".dat"], usecols=(0, 1)).T for b in "gri"]
    luminosity = sdss_library(archive, curve, filters)
    details = {}
    for case in CASES:
        case_profiles, details[case] = measure_model(runs, case, luminosity, files)
        profile.update(case_profiles)
    report = provenance(files, ["inputs.py", "spiral.py"])
    report.update(distance_Mpc=8.6, redshift=REDSHIFT, axis_ratio=Q, seeing_fwhm_arcsec=FWHM_ARCSEC,
                  time_Myr=500, colours=["g-r", "r-i"], aperture_arcsec=[6, 192],
                  gradient_arcsec=[24, 192], cases=details)
    summary = {k: metrics(v, errors if k == "NGC3184" else None) for k, v in profile.items()}
    for case in CASES:
        for key in ("colours_mag", "gradient_mag_kpc"):
            summary[case + "_direct"]["minus_observed_" + key] = (
                np.subtract(summary[case + "_direct"][key], summary["NGC3184"][key]).tolist())
    report["summary"] = summary
    with (dest / "profiles.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["arcsec", "kpc", "colour", *profile, "obs_error_mag"])
        for j, r in enumerate(RADII):
            for i, name in enumerate(report["colours"]):
                writer.writerow([r, f"{r*KPC_PER_ARCSEC:.6f}", name,
                                 *(f"{colours(p)[j,i]:.6f}" for p in profile.values()),
                                 f"{np.hypot(errors[j,i], errors[j,i+1]):.6f}"])
    figure(dest, profile, errors)
    write_json(dest / "spiral.json", report)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("runs", "archive", "curve", "references", "dest"):
        parser.add_argument(arg, type=Path)
    run(**vars(parser.parse_args()))
