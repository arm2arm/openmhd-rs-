"""UVIS2 response from the STScI system throughput and aperture tables."""
import csv
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import sys
import zipfile

from astropy import constants as const
import numpy as np
from scipy.optimize import lsq_linear
from scipy.special import ndtr

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from light import BANDS, UVIS, integrate
sys.path.pop(0)

EE_SHA = "57dfa01d79a27d4dd16bb69ee03ecc7bd104c7b2df1ab8ca0b7f8ef450f311e2"
EE_FILE = "wfc3uvis2_aper_007_syn.csv"
AREA = 45238.93416  # cm^2, SYNPHOT HST area
SCALE = 0.04  # arcsec/pixel, ideal rectified UVIS grid
SKY = (0.0377, 0.0099, 0.0018)  # electron/s/pixel, IHB cycle 22 Table 9.1
DARK = 10.5 / 3600  # electron/s/pixel, IHB Table 5.1
READ = 3.1  # electron RMS per read
SIGMAS = np.geomspace(0.5, 40, 37)  # pre-pixel Gaussian widths in detector pixels


def digest(path):
    with path.open("rb") as stream:
        h = sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


@dataclass(frozen=True)
class Response:
    band: str
    integral: float
    pivot: float
    profile: tuple  # (sigma in pixels, fraction of flux)

    @property
    def rate_per_fnu(self):
        return AREA * self.integral / const.h.cgs.value

    @property
    def ab_zp(self):
        return 2.5 * np.log10(self.rate_per_fnu) - 48.60

    def rate_per_lnu(self, mpc):
        """Electrons/s per solar luminosity/Hz, Euclidean isotropic equivalent."""
        return (self.rate_per_fnu * const.L_sun.cgs.value
                / (4 * np.pi * (1e6 * mpc * const.pc.cgs.value)**2))


def aperture_table(path):
    """Use only the three named chip-2 filters. Keep every radius for audit."""
    if digest(path) != EE_SHA:
        raise ValueError("unexpected STScI UVIS2 encircled-energy CSV")
    with path.open(newline="") as stream:
        rows = csv.reader(stream)
        radii = np.array([float(x.split("#")[1]) for x in next(rows)[2:]])
        table = {row[0].lower(): np.array(row[2:], dtype=float)
                 for row in rows if row[0].lower() in BANDS}
    return radii, table


def circle_areas(radius):
    """Pixel areas inside a centred circle. Return one quadrant, including axes."""
    # F(x,y) is the disk area inside [0,x] x [0,y]. Integrate y then sqrt(r²-t²).
    bounds = np.clip(np.arange(int(np.ceil(radius)) + 2) - 0.5, 0, radius)
    x, y = bounds[None, :], bounds[:, None]
    split = np.minimum(x, np.sqrt(np.maximum(radius**2 - y**2, 0)))

    def primitive(t):
        return 0.5 * (t * np.sqrt(np.maximum(radius**2 - t**2, 0))
                      + radius**2 * np.arcsin(t / radius))

    areas = np.diff(np.diff(y * split + primitive(x) - primitive(split), axis=0), axis=1)
    # Reflect the two half-axis strips and the quarter of the central pixel.
    areas[0, :] *= 2
    areas[:, 0] *= 2
    return np.clip(areas, 0, 1)


def point_line(x, sigma):
    """Fraction in a unit pixel for a Gaussian point response, integrated once."""
    r = np.abs(x)
    return ndtr((0.5 - r) / sigma) - ndtr((-0.5 - r) / sigma)


def centred_psf(profile):
    """Separate point calibration image, in fractions per detector pixel."""
    radius = int(np.ceil(8 * max(sigma for sigma, _ in profile)))
    x = np.arange(-radius, radius + 1)
    kernel = np.zeros((len(x), len(x)))
    for sigma, weight in profile:
        line = point_line(x, sigma)
        kernel += weight * np.outer(line, line)
    return kernel


def response_matrix(radii):
    """Encircled energies of the basis on a pixel-centred detector image."""
    rows = []
    for radius in radii / SCALE:
        areas = circle_areas(radius)
        line = point_line(np.arange(len(areas)), SIGMAS[:, None])
        line[:, 1:] *= 2  # both signs of each nonzero coordinate
        rows.append(np.sum((line @ areas) * line, axis=1))
    return np.stack(rows)


def fit_profile(matrix, ee):
    # Hold out every fourth aperture for interpolation checks, including 0.16".
    use = np.arange(len(ee)) % 4 != 3
    a = np.vstack((matrix[use], np.full(len(SIGMAS), 100.0)))
    result = lsq_linear(a, np.r_[ee[use], 100.0], bounds=(0, np.inf),
                        method="bvls", tol=1e-12)
    if not result.success:
        raise ValueError("UVIS2 PSF fit did not converge")
    keep = result.x > 1e-10
    return tuple(zip(SIGMAS[keep], result.x[keep] / result.x[keep].sum()))


def calibrate(directory):
    archive = directory / "UVIS.zip"
    if digest(archive) != UVIS:
        raise ValueError("unexpected STScI UVIS.zip")
    radii, curves = aperture_table(directory / EE_FILE)
    matrix = response_matrix(radii)
    responses = []
    with zipfile.ZipFile(archive) as filters:
        for band in BANDS:
            with filters.open(f"wfc3_uvis2_{band}.txt") as f:
                wave, throughput = np.loadtxt(f).T
            integral = integrate(throughput / wave, wave)
            pivot = np.sqrt(integrate(throughput * wave, wave) / integral)
            responses.append(Response(band, integral, pivot, fit_profile(matrix, curves[band])))
    return responses
