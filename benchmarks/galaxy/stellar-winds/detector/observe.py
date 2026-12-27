#!/usr/bin/env python3
"""Project a legacy linear galaxy map onto an idealized WFC3/UVIS2 cutout."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import platform
import sys

import astropy
from astropy.io import fits
import numpy as np
import scipy

from camera import Exposure, Field
from response import (AREA, BANDS, DARK, EE_SHA, READ, SCALE, SKY, UVIS,
                      calibrate, centred_psf, digest)


def read_map(source, view):
    with np.load(source, allow_pickle=False) as data:
        raw = data["lnu_per_kpc2"]
        if (raw.ndim != 3 or raw.shape[2] != 3 or min(raw.shape) < 1
                or raw.dtype.kind != "f" or not np.isfinite(raw).all() or np.any(raw < 0)):
            raise ValueError("expected finite nonnegative [height,width,3] linear luminosities")
        if tuple(str(b).lower() for b in data.get("bands", BANDS)) != BANDS:
            raise ValueError("expected F555W, F438W, F336W in that order")
        observer = "+z" if view == "face" else "-y"
        if str(data.get("observer", observer)) != observer:
            raise ValueError("view conflicts with the map's observer")
        spacing = float(data.get("kpc_per_pixel", 30.0 / raw.shape[1]))
        time = float(data["time_gyr"]) if "time_gyr" in data else None
        dust = bool(data["dust"]) if "dust" in data else None
    return raw, spacing, time, dust


def write_fits(path, meta, response, channel, arrays):
    field, obs = meta["field"], meta["exposure"]
    head = fits.Header()
    head["OBJECT"] = "Mock isolated disc"
    head["TELESCOP"] = "HST"
    head["INSTRUME"] = "WFC3"
    head["DETECTOR"] = "UVIS"
    head["CCDCHIP"] = 2
    head["FILTER"] = response.band.upper()
    head["FEEDBACK"] = meta["case"]
    head["VIEW"] = meta["view"]
    if meta["time_gyr"] is not None:
        head["TIMEGYR"] = meta["time_gyr"], "Gyr from simulation start"
    if meta["dust"] is not None:
        head["DUST"] = meta["dust"], "Input reports dust attenuation"
    head["DISTMPC"] = field["mpc"], "Mpc, Euclidean"
    head["PIXSCALE"] = SCALE, "arcsec/pixel"
    head["PIXPC"] = meta["pitch_pc"], "pc/pixel"
    head["INPUTPC"] = 1000 * meta["input_pitch_kpc"], "Input pc/pixel"
    head["AREA"] = AREA, "HST primary cm^2"
    head["PHOTPLAM"] = response.pivot, "Angstrom"
    head["TINT"] = response.integral, "Integral T(lambda) dln(lambda)"
    head["ABMAGZP"] = response.ab_zp, "AB mag for 1 electron/s"
    head["PHOTFNU"] = 1e23 / response.rate_per_fnu, "Jy per electron/s"
    head["LNU2RATE"] = response.rate_per_lnu(field["mpc"]), "(electron/s)/(solLum/Hz)"
    head["EXPTIME"] = obs["seconds"] * obs["reads"], "Total seconds"
    head["NCOMBINE"] = obs["reads"], "Equal registered exposures"
    head["SKYRATE"] = obs["sky"][channel], "electron/s/pixel"
    head["DARKRATE"] = obs["dark"], "electron/s/pixel"
    head["RDNOISE"] = obs["read_noise"], "electron RMS per read"
    head["SEED"] = obs["seed"], "PCG64 seed, paired with BANDIDX"
    head["BANDIDX"] = channel
    head["PSFMOD"] = "UVIS2 EE 007 Gaussian mixture"
    head["INPSHA"] = meta["input_sha256"]
    head["UVISSHA"] = UVIS
    head["EESHA"] = EE_SHA
    head.add_history("Rest frame, ideal linear coadd. Exact mean sky and dark subtracted.")
    head.add_history("No cosmic rays, CTE, saturation model, distortion or drizzle.")
    hdus = []
    for name, units, plane in zip(("MODEL", "SCI", "VAR", "PSF"),
                                  ("electron", "electron", "electron2", "1"),
                                  (*arrays, centred_psf(response.profile))):
        hdr = head.copy()
        hdr["EXTNAME"] = name
        hdr["BUNIT"] = units
        for axis, coord in enumerate(("X", "Y" if meta["view"] == "face" else "Z"), start=1):
            hdr[f"CTYPE{axis}"] = "LINEAR"
            hdr[f"CUNIT{axis}"] = "arcsec"
            hdr[f"CNAME{axis}"] = coord
            hdr[f"CRPIX{axis}"] = (plane.shape[-axis] + 1) / 2
            hdr[f"CDELT{axis}"] = SCALE
            centre = field["centre"][axis - 1]
            hdr[f"CRVAL{axis}"] = 0. if name == "PSF" else centre * 1000 * SCALE / meta["pitch_pc"]
        hdu = (fits.ImageHDU if hdus else fits.PrimaryHDU)(data=plane[::-1].copy(), header=hdr)
        hdus.append(hdu)
    product = fits.HDUList(hdus)
    product.update_extend()
    for hdu in product:
        # Add checksums after EXTEND and without a wall-clock timestamp.
        hdu.add_checksum(when="OpenMHD mock observation")
    product.writeto(path)
    with fits.open(path) as check:
        check.verify("exception")
        for hdu in check:
            if hdu.verify_checksum() != 1 or hdu.verify_datasum() != 1:
                raise ValueError(f"{path.name} checksum failed in {hdu.name}")


def observe(source, calibration, out, case, view, field, obs):
    raw, spacing, time, dust = read_map(source, view)
    field.validate(raw.shape, spacing)
    responses = calibrate(calibration)
    out.mkdir(parents=True, exist_ok=False)
    here = Path(__file__).resolve().parent
    files = [here / f for f in ("camera.py", "observe.py", "response.py")]
    files += [here.parent / f for f in ("light.py", "measure.py")]
    files.append(here.parents[1] / "bar" / "orbits.py")
    meta = dict(case=case, view=view, time_gyr=time, dust=dust, input_sha256=digest(source),
                UVIS_sha256=UVIS, EE_sha256=EE_SHA, input_pitch_kpc=spacing,
                input_shape=list(raw.shape), field=asdict(field), exposure=asdict(obs),
                pitch_arcsec=SCALE, pitch_pc=1000 * field.pitch,
                field_kpc=[field.nx * field.pitch, field.ny * field.pitch],
                source_sha256={f.name: digest(f) for f in files},
                runtime=dict(machine=platform.machine(), python=platform.python_version(),
                             astropy=astropy.__version__, scipy=scipy.__version__, numpy=np.__version__),
                bands={})
    if field.pitch < spacing:
        print("Warning: detector pixels sample below the input grid. No new structure is resolved.",
              file=sys.stderr)
    for i, response in enumerate(responses):
        plane = raw[:, :, i]
        rate_factor = response.rate_per_lnu(field.mpc)
        before = field.project(plane, spacing).sum()
        rate = field.project(plane, spacing, response.profile) * rate_factor
        model, sci, var = obs.observe(rate, i)
        path = out / (response.band + ".fits")
        write_fits(path, meta, response, i, (model, sci, var))
        per_read = (rate.max() + obs.dark + obs.sky[i]) * obs.seconds
        if per_read > 63000:
            print(f"Warning: {response.band} peak exceeds 63000 electrons/read. "
                  "Linear response extrapolated.", file=sys.stderr)
        meta["bands"][response.band] = dict(
            sha256=digest(path), ab_zp=response.ab_zp, pivot_A=response.pivot,
            integral=response.integral, sigma_pixel_and_weight=response.profile,
            rate_per_lnu=rate_factor,
            map_e=plane.sum(dtype=float) * spacing**2 * rate_factor * obs.total,
            cutout_before_psf_e=before * rate_factor * obs.total,
            model_e=model.sum(), science_e=sci.sum(), peak_e_per_read=per_read,
            mean_residual_sigma=(sci - model).sum() / np.sqrt(var.sum()),
            median_snr=np.median(model / np.sqrt(var)))
        print(path.name, f"{model.sum():.8g} expected source electrons", flush=True)
    (out / "record.json").write_text(json.dumps(meta, indent=2, allow_nan=False) + "\n")
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="linear lnu_per_kpc2 NPZ")
    parser.add_argument("calibration", type=Path, help="directory with UVIS.zip and EE CSV")
    parser.add_argument("out", type=Path, help="new directory for this observation")
    parser.add_argument("--case", default="unknown", help="feedback label for metadata")
    parser.add_argument("--view", choices=("face", "edge"), required=True)
    parser.add_argument("--distance-mpc", type=float, required=True)
    parser.add_argument("--pixels", type=int, nargs=2, metavar=("NX", "NY"), required=True)
    parser.add_argument("--centre-kpc", nargs=2, type=float, default=(0., 0.), metavar=("X", "Y_OR_Z"))
    parser.add_argument("--seconds", type=float, default=600., help="seconds per exposure")
    parser.add_argument("--reads", type=int, default=4, help="number of exposures per filter")
    parser.add_argument("--sky", type=float, nargs=3, default=SKY, metavar=("V", "B", "U"),
                        help="sky rates in electron/s/pixel")
    parser.add_argument("--dark", type=float, default=DARK, help="electron/s/pixel")
    parser.add_argument("--read-noise", type=float, default=READ, help="electron RMS per read")
    parser.add_argument("--seed", type=int, default=20261227)
    a = parser.parse_args()
    field = Field(a.distance_mpc, *a.pixels, tuple(a.centre_kpc))
    obs = Exposure(a.seconds, a.reads, tuple(a.sky), a.dark, a.read_noise, a.seed)
    observe(a.source, a.calibration, a.out, a.case, a.view, field, obs)


if __name__ == "__main__":
    main()
