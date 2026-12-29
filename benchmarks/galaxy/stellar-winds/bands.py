#!/usr/bin/env python3
"""Save linear FITS image planes and a matched display of the three HST bands."""
from pathlib import Path
import json
import sys
import zipfile

from astropy.io import fits
import numpy as np
from PIL import Image


def export(source, output, dust=None):
    with np.load(source) as image:
        if bool(image.get("dust", False)) != (dust is not None):
            raise ValueError(f"{source} has inconsistent dust metadata")
        bands = image["bands"].tolist()
        raw = image["lnu_per_kpc2"]
        scale = 2*float(image["kpc_per_pixel"])
        elapsed = float(image["time_gyr"])
    case, view = source.stem.split("-")
    if dust is not None:
        stats = dust["cases"][case]["views"][view]
        if bands != dust["filters"]:
            raise ValueError("unexpected filter order")
    h, w, channels = raw.shape
    # Bin 2x2 in surface luminosity density and turn image rows into increasing
    # y or z. All maps have the same central pixel reference and sense.
    grid = raw.reshape(h//2, 2, w//2, 2, channels).mean(axis=(1, 3), dtype=np.float64)
    np.testing.assert_allclose(grid.sum(axis=(0, 1))*4, raw.sum(axis=(0, 1), dtype=np.float64),
                               rtol=2e-10, atol=0)
    hdus = []
    for c, band in enumerate(bands):
        data = grid[::-1, :, c].astype(np.float32)
        hdu = (fits.PrimaryHDU if c == 0 else fits.ImageHDU)(data=data)
        head = hdu.header
        head["EXTNAME"] = band.upper()
        head["FILTER"] = band.upper()
        head["OBJECT"] = "Mock isolated rotating galaxy"
        head["MODEL"] = "BC03 Padova 1994 Chabrier"
        head["BANDPASS"] = "HST WFC3 UVIS2"
        head["FEEDBACK"] = case
        head["VIEW"] = view
        head["TIMEGYR"] = elapsed, "Gyr from start"
        head["DISKAGE"] = 5., "Assumed disc age at start (Gyr)"
        head["BULGEAGE"] = 10., "Assumed bulge age at start (Gyr)"
        head["BUNIT"] = "solLum Hz-1 kpc-2", "Stellar luminosity surface density"
        for axis, name in ((1, "X"), (2, "Y" if view == "face" else "Z")):
            head[f"CTYPE{axis}"] = "LINEAR"
            head[f"CNAME{axis}"] = name
            head[f"CUNIT{axis}"] = "kpc"
            head[f"CRVAL{axis}"] = 0.
            head[f"CRPIX{axis}"] = (data.shape[-axis]+1)/2.
            head[f"CDELT{axis}"] = scale
        if dust is None:
            head.add_history("Rest frame. No dust, nebular emission, PSF, display stretch or noise.")
        else:
            head["DUSTMOD"] = "WD01 D03", "Milky Way direct beam extinction"
            head["DUSTMET"] = dust["dust_to_metals"], "Dust fraction of eligible metals"
            head["DUSTMAXK"] = dust["temperature_cut_K"], "K, also include star-forming gas"
            head["DUST_RV"] = dust["rv"]
            head["EYESIDE"] = stats["observer"], "Direction from stars to observer"
            head["ATTENMAG"] = stats["attenuation_mag"][c], "Integrated attenuation in this view (mag)"
            head.add_history("Rest frame starlight after foreground Voronoi-cell extinction.")
            head.add_history("No scattered return, nebular emission, PSF, stretch or noise.")
        hdus.append(hdu)
        luminosity = np.arcsinh(grid[:, :, c]/1.6e-8)/np.arcsinh(7.e-6/1.6e-8)
        mono = Image.fromarray(np.uint8(np.clip(luminosity*255, 0, 255)))
        mono.save(output / f"{source.stem}-{band}.png")
    path = output / f"{source.stem}.fits"
    fits.HDUList(hdus).writeto(path, overwrite=True, checksum=True)
    with fits.open(path) as check:
        check.verify("exception")
        for i, image in enumerate(check):
            if image.verify_checksum() != 1 or image.verify_datasum() != 1:
                raise ValueError(f"{path}: integrity check failed")
            np.testing.assert_array_equal(image.data, grid[::-1, :, i].astype(np.float32))
    print(source.stem, [h.name for h in hdus], data.shape, scale, "kpc per pixel")


if __name__ == "__main__":
    root = Path(sys.argv[1])
    dust_path = root / "dust.json"
    dust = json.loads(dust_path.read_text()) if dust_path.is_file() else None
    archive = root / ("WFC3-UVIS2-dust.zip" if dust else "WFC3-UVIS2.zip")
    out = root / "filters"
    out.mkdir(exist_ok=True)
    for case in ("thermal", "kinetic"):
        for view in ("face", "edge"):
            export(root / f"{case}-{view}.npz", out, dust)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        pairs = [root/f"{case}-{view}.png" for case in ("thermal", "kinetic") for view in ("face", "edge")]
        for path in sorted([*out.glob("*.fits"), *out.glob("*.png"), *pairs, root / "stars.png"]):
            z.write(path, path.name)
        if dust:
            z.write(dust_path, dust_path.name)
            z.write(root / "edge-comparison.png", "edge-comparison.png")
            note = """The gas simulation follows metals. In this rendering 30% of metal mass
in star-forming gas or gas below 8000 K is assigned to dust. The observer
is on +z (face) or -y (edge). Direct light uses the WD01/D03 Milky Way
extinction curve with R_V = 3.1 and each star's own foreground column.
There is no return of scattered light or thermal dust emission. See
benchmarks/galaxy/stellar-winds/DUST.md and the enclosed dust.json.
The comparison shows the F555W fraction removed from the original maps.
Pixels below 1.6e-9 solar luminosities per Hz per square kpc in the
original are set to black in that fraction map only."""
        else:
            note = "These stellar images omit dust."
        z.writestr("README.txt", f"""OpenMHD-RS | 500 Myr | Isolated stellar disc and bulge

kinetic reserves 25% of the supernova budget for paired gas kicks.
thermal uses the original thermal model. Both start with the same galaxy.
face is x,y and edge is x,z. The field width is 30 kpc in both views.
F555W, F438W and F336W map to red, green and blue with fixed display
gains 1, 1.20 and 1.85 and a common asinh stretch. The monochrome PNGs
share one stretch and omit those gains. Each FITS plane is a linear,
rest-frame band-averaged luminosity per Hz per area, in solar luminosities
per Hz per square kpc at 25 pc per pixel. No distance or sky WCS is assumed.
The stellar populations use BC03 Padova 1994 and the Chabrier IMF, the
particle metal fraction and age, and HST WFC3 UVIS2 system throughputs.
Starting ages of original disc and bulge stars are assumed to be 5 and
10 Gyr. New stars use their own birth times.

{note}

There is no gas emission, detector noise or Hubble PSF. These are smoothed
stellar populations. The bright knots do not resolve individual stars.
Source revision 4dfb0568. See benchmarks/galaxy/stellar-winds/README.md.
""")
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None or len(z.namelist()) != (24 if dust else 22):
            raise ValueError("incomplete image archive")
