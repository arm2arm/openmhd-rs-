# Mock WFC3/UVIS2 cutouts at 500 Myr

Each panel shows the central **25.13 kpc** of a [nonmagnetic disc](../PROTOCOL.md),
using the [archived direct starlight through dust](../DUST.md). The four
observations are independent. At the example distance of 75 Mpc, the
1728 × 1728 face-on and 1728 × 384 edge-on cutouts span 69.12″ × 69.12″
and 69.12″ × 15.36″. Each fits inside one UVIS2 chip. Even the original
30 kpc square subtends 82.51″ on a side, taller than this chip.

![Expected source electrons converted back to a matched colour scale in both views](model.png)

![Same cutouts with source, sky, dark and read noise after mean background subtraction](sci.png)

The plates average 3 × 3 **linear** pixels, convert the coadd to equivalent
surface luminosity, clip negative values for display only and use the same
[gains and asinh stretch](../starlight.py) for all panels. Inspect the FITS
planes for photometry. A blue knot represents a stellar population. The
two feedback prescriptions also differ in their thermal regulation.

## Reproduce the cutouts

Run from this directory. Use Python 3.12 with NumPy, SciPy and Astropy,
plus Pillow and Matplotlib for the preview. Set `MAPS` to the directory
of [linear NPZ maps](../DUST.md#checks-and-reproduction). Set `CAL` and
`OUT` to fresh absolute paths outside the source tree. The STScI files
stay external. The reader checks both SHA-256 values before use.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1 NUMEXPR_NUM_THREADS=1
mkdir -p "$CAL"
curl -fLsS https://www.stsci.edu/files/live/sites/www/files/home/hst/instrumentation/wfc3/performance/throughputs/_documents/UVIS.zip -o "$CAL/UVIS.zip"
curl -fLsS https://www.stsci.edu/files/live/sites/www/files/home/hst/instrumentation/wfc3/data-analysis/photometric-calibration/uvis-encircled-energy/_documents/wfc3uvis2_aper_007_syn.csv -o "$CAL/wfc3uvis2_aper_007_syn.csv"
seed=270
for case in kinetic thermal; do
  for view in face edge; do
    seed=$((seed+1))
    ny=1728
    if [ "$view" = edge ]; then ny=384; fi
    python3 -B observe.py "$MAPS/$case-$view.npz" "$CAL" "$OUT/$case-$view" \
      --case "$case" --view "$view" --distance-mpc 75 --pixels 1728 "$ny" \
      --seed "$seed" --seconds 600 --reads 4
  done
done
python3 -B preview.py "$OUT"
```

`observe.py` accepts one input and creates a new output directory. Future
maps need only a finite nonnegative floating `lnu_per_kpc2[H,W,3]` in
solar luminosities Hz⁻¹ kpc⁻², photon-weighted through these same passbands
in F555W, F438W, F336W order. Supply `kpc_per_pixel` for square samples
(default 30/W kpc), and optionally `bands`, `time_gyr`, `dust` and
`observer`. Input rows run from positive to negative y (face, +z observer)
or z (edge, −y observer). `--centre-kpc X Y_OR_Z` moves the field relative
to the map centre. `--distance-mpc` and `--pixels NX NY` are mandatory.
Keep the field inside the map and leave a margin for PSF wings. The
four-panel `preview.py` is specific to the example settings.

Each `f*.fits` has four float64 HDUs. `MODEL` is the expected source in
electrons, `SCI` is one signed noisy realization in electrons and `VAR`
is its expected variance in electrons². `PSF` is a dimensionless,
pixel-centred unit point response on its own grid. The linear coordinates
are angular offsets with positive x right and y or z up, without a
celestial position. `PHOTFNU × SCI / EXPTIME` gives Jy per pixel.
`record.json` gives input, calibration, code and output hashes, versions,
seed, PSF weights, the original map total, the geometric cutout total and
the flux after the PSF. Keep the environment fixed for byte comparisons.

## Detector model

* **Photometry.** Use the [STScI system throughput](https://www.stsci.edu/hst/instrumentation/wfc3/performance/throughputs)
  at the reference epoch 2009-06-26 and the
  [SYNPHOT HST area](https://ssb.stsci.edu/doc/stsci_python_x/pysynphot.doc/html/refdata.html)
  $A=45238.93416$ cm². For each filter compute $I=\int T(\lambda)d\lambda/\lambda$
  by trapezoids on its native wavelength grid. For the [parent band average](../light.py)
  integrated over a detector pixel after blurring, the electron rate is
  $R=A I L_\odot L_\nu/(4\pi D^2 h)$ with $D$ in cm,
  $L_\odot=3.828\times10^{33}$ erg/s and $h$ in erg s. No extra filter
  factor, bandwidth, quantum efficiency or gain is applied. This is a
  Euclidean rest-frame placement with no redshift or K correction.
* **PSF.** Fit a circular mixture of Gaussians to the [STScI UVIS2
  encircled energies](https://www.stsci.edu/hst/instrumentation/wfc3/data-analysis/photometric-calibration/uvis-encircled-energy)
  (table 007, standard-star aperture measurements with model wings). For
  37 logarithmic widths from 0.5 to 40 pixels [the fit](response.py)
  integrates each basis over square pixels and weights pixels by exact
  circular aperture overlap. Nonnegative least squares fits 39 of 51
  radii, withholding every fourth. A weight-100 unit-sum row and final
  normalization enforce unit flux. The resulting average response omits
  diffraction spikes, field, focus and within-band colour variation.
  The shape between 1.98″ and 6″ is weakly constrained.
* **Sampling.** [The projector](camera.py) treats input pixels as finite
  squares of constant brightness. For each Gaussian, the 1D transfer
  weight is $\int_a^b dx\int_u^v ds\,G_\sigma(x-s)$ in detector pixels.
  Integrate analytically on both axes with the primitive of the normal
  CDF, multiply by detector pixel area in kpc² and sum components.
  Pixel response enters once. The pitch is $D\,0.040/206265$ in the
  same length units as $D$ (code uses radians). The input is zero beyond
  its edges. Integrate across the field boundary with eight-sigma
  support per component. Cropped light is never renormalized.
* **Noise.** For $n$ equal registered exposures, total $t$ seconds,
  $M=Rt$, $B=(s+d)t$, draw
  $\mathrm{SCI}=\mathrm{Poisson}(M+B)-B+\mathcal N(0,nr^2)$
  with variance $M+B+nr^2$. PCG64 uses the seed and band index 0–2.
  `--sky` defaults to 0.0377, 0.0099, 0.0018 electrons/s/pixel from the
  [Cycle 22 handbook, Table 9.1](https://www.stsci.edu/files/live/sites/www/files/home/hst/documentation/_documents/wfc3/wfc3_ihb_cycle22.pdf#page=194).
  `--dark` defaults to 10.5/3600 electrons/s/pixel and `--read-noise` to
  3.1 electrons RMS per read from [WFC3 IHB, Table 5.1](https://hst-docs.stsci.edu/wfc3ihb/chapter-5-wfc3-detector-characteristics-and-performance/5-1-overview-of-this-chapter).
  These are illustrative backgrounds, independent of calibration epoch and
  sky position. The example uses four 600 s exposures per band by choice.

## What the camera resolves

At 75 Mpc one pixel spans 14.54 pc, versus 12.5 pc per input pixel.
Interpolating between measured apertures gives PSF half-light radii of
24.1–24.6 pc. The input already has 32–200 pc Gaussian widths
(75–471 pc FWHM) and the gravity softening is 150 pc. The 43.63 pc
preview samples and the finer science pixels cannot recover individual
stars or resolve smaller dust features. Below 64.46 Mpc the detector
samples the archived grid more finely than its input pitch.

The noise model assumes a perfectly known mean background and independent
linear pixels. There are no cosmic rays, saturation or bleed, flat-field
errors, distortion, dithering, drizzle, hot pixels, post-flash or charge
transfer loss. In particular the F336W mean sky plus dark is only
2.83 electrons per read. [Real low-background CTE losses](https://hst-docs.stsci.edu/wfc3ihb/chapter-6-uvis-imaging-with-wfc3/6-9-uvis-charge-transfer-efficiency)
can matter. The maps inherit the parent assumptions about stellar ages,
dust and absent scattered light and nebular emission.

[Measurements, checks and replay](VALIDATION.md) · [Four observations and file hashes](examples.json)
