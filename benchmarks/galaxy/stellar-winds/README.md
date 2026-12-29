# Stellar light and gas above a barred spiral

These results describe the original pair. The [fivefold repeat](fivefold/README.md)
compares both samplings and separates the initial expansion from later flow.

Both [registered discs](PROTOCOL.md) formed a bar and spiral arms over
500 million years. The model with kinetic feedback produced gas moving
outward on both sides. At a height of 1 kpc the estimated outward rate
averaged **0.200 solar masses per year** with winds and **0.0084** with
thermal feedback alone. Gas moving toward the plane dominated both
estimates. These rates are sensitive to spatial resolution.

[Outward gas movie](../../../docs/images/stellar-winds/outward.mp4) ·
[All vertical motion](../../../docs/images/stellar-winds/flows.mp4) ·
[Flux and star formation histories](history.png) · [Measurements](rows/) ·
[Same views with dust extinction](DUST.md) · [Dust movie and measurements](DUST_MOVIE.md)

![Face-on and edge-on mock HST stellar light in the wind and thermal models](../../../docs/images/stellar-winds/stars.png)

The initial conditions contain a live halo, a bulge, 50 billion solar
masses of disc stars, 5 billion solar masses of disc gas and a dilute
external atmosphere. The first frames are byte-identical. There is no
central black hole or magnetic field. The model with winds reserves 25%
of supernova energy, with a target mass loading of two. This also reduces
thermal feedback and changes the density threshold. The larger stellar
mass in this run measures the combined effect. The two samplings still
provide only one realisation each.

## Reading the movies

The two gas movies sample the same 101 epochs, 5 Myr apart. The left panels
show stellar populations in the disc, with fixed x and y axes. In the
right panels the yellow layer is the local rate of locking mass in long-lived
stars. Gas motion is measured relative to the bulk velocity of the bulge.
The horizontal lines lie at z = ±1 kpc. All gas panels select cylindrical
radius below 15 kpc and use the same physical scale in x and z.

- **Outward only** shows cell centres moving away from the plane at
  20–50 km/s in orange and above 50 km/s in violet. The thermal control
  also has fast motions within the disc. Its fast outward rate at the
  measurement layers is zero at all saved epochs.
- **All motion** shows the projected gas mass in grey and gas moving
  vertically faster than 20 km/s in orange outward and blue inward.
  Arrows show the mass-weighted mean vertical velocity in 1.5 × 1 kpc
  bins with at least 10⁴ solar masses and speed above 20 km/s.
  Arrow lengths are clipped for readability. Colour and arrows can
  disagree where gas moving both ways projects onto one bin.
- The images use Gaussian smoothing of the projected centres. The cell
  symbols do not follow individual parcels. A cell can launch more
  than once, remain bound, or exchange mass with its neighbours.

The instantaneous outward rate on both sides peaked at 0.583 solar masses
per year at 410 Myr in the wind run. At the final epoch the rate was
0.474, including 0.359 moving faster than 50 km/s. The corresponding
thermal values were 0.029 and zero.

![Measured star formation, bar amplitude and both directions of gas flow](history.png)

## Measurements

The first seven rows are trapezoidal means over the full 500 Myr in solar
masses per year. The SFR samples the instantaneous cold phase. Expected
mass instead integrates the source at every internal step. The two
mass totals distinguish the expectation from the sampled star particles.
The counts and cumulative transfers refer to the end of each run.

<!-- replay: python3 summary.py rows -->
| Quantity | Thermal only | With winds |
|---|---:|---:|
| Instantaneous SFR | 2.4522 | 3.0844 |
| Out above | 0.0029 | 0.1019 |
| Out below | 0.0054 | 0.0981 |
| Out on both sides | 0.0084 | 0.2001 |
| Out above 50 km/s | 0.0000 | 0.0664 |
| In on both sides | 25.4590 | 20.4716 |
| Net outward | -25.4506 | -20.2716 |
| Share out from cells wider than 0.5 kpc | 75.2% | 66.2% |
| Share in from cells wider than 0.5 kpc | 90.8% | 69.1% |
| Expected locked mass (10⁹ M☉) | 1.2486 | 1.5665 |
| Mass in new stars (10⁹ M☉) | 1.2635 | 1.5646 |
| Paired kicks | 0 | 4180 |
| Kicked mass (10⁹ M☉) | 0.0000 | 1.1990 |
| Energy reserved to date (J) | 0 | 1.8212e+50 |
| Energy spent (J) | 0 | 6.9698e+49 |
| Energy pending (J) | 0 | 1.1242e+50 |
| Maximum relative wind imbalance | 0.00e+00 | 9.41e-15 |
| Maximum relative change in mass | 7.99e-15 | 4.22e-15 |
| Maximum relative change in corrected metals | 6.33e-14 | 7.34e-14 |
| Maximum relative change in corrected total energy | 1.54e-03 | 2.68e-04 |
| Maximum momentum ratio | 3.74e-07 | 3.74e-07 |
| Refused cell sources | 5 | 36 |
| Cloud mixing cell steps | 1490100 | 646877 |
| Steps | 1247 | 1162 |
| First sustained A₂ ≥ 0.2, all rings (Myr) | 135 | 135 |
| Final A₂, all rings | 0.376 | 0.370 |
| First sustained A₂ ≥ 0.2, aligned rings (Myr) | 190 | 165 |
| Final A₂, aligned rings | 0.376 | 0.370 |

**Resolution.** The extra width diagnostic uses the cube root of cell
volume as an approximate scale. In the wind case 66% of the outward
estimate comes from cells larger than the 0.5 kpc sampling thickness by
this measure. The signed sum is a velocity-weighted estimate from cell
centres. It cannot be integrated to count distinct crossings, infer the
mass permanently lost, or establish escape. The actual galaxy has a
finite static atmosphere initially and reflecting gas walls at the edges
of its 500 kpc box. The finer pair tests the sampling of these layers.
A surface flux measurement and a check of returning material are still
needed before interpreting a galactic mass loading.

**Conservation.** Relative changes use the initial value and include every
output. Corrected metals subtract synthesis. Corrected energy subtracts
net thermal exchange, the energy floor and spent wind credit. The
momentum ratio divides the magnitude of the total by the sum of magnitudes.
The wind ledger met its registered 10⁻¹⁰ limit at each sample. It spent
38.3% of the energy reserved for launches. The rest remains in cells.
The total energy has a separate, larger residual. The source skipped
cooling in 36 cell steps with winds and 5 without. Mixing counts gas
cells whose two-phase state needed mixing into the hot phase. These
limitations remain in the record.

**Bar.** The full 8 kpc aperture can pick a spiral arm. The second
measurement applies the existing [20° alignment rule](../bar/PROTOCOL.md#amendment-2-25-december-2026-where-the-bar-ends).
Both require 41 consecutive samples at or above 0.2. The inner bar met
this rule starting at 165 Myr with winds and 190 Myr without them. The
two start times alone do not establish that winds accelerate bar growth.

**Projection check.** All masses and rates use the original double-precision
measurements. The bar uses positions and masses from the single-precision
display files. Recomputing the rates from those files found one extra gas
centre on the inclusive slab edge at 30 Myr in the thermal run. Rounding
to z = −0.75 kpc adds 0.00527 solar masses per year to the displayed-data
inward estimate. Removing that contribution recovers the recorded rate.
The [checker](measure.py) reports it and retains the original row.

## From stellar spectra to camera images

The [independent photometry checks](photometry/README.md) compare synthetic
magnitudes with synphot and match SDSS apertures to NGC 3184. The
[population experiment](populations/README.md) assigns initial age and
abundance distributions, adds hydrogen emission and screens stars in
their birth clouds. These are assumptions about how to calculate light
from the same particle orbits.

The [diffuse transfer calculation](transfer/README.md) follows scattered
light and thermal emission for both the original sources and the
[updated spectra](transfer/POPULATIONS.md). The [detector model](detector/README.md)
produces WFC3/UVIS2 cutouts. See the [combined camera measurements](detector/COMBINED.md)
for all stages together. The original film uses the direct beam only.

## Mock Hubble colours

The static maps span 30 kpc horizontally and include the bulge from the
final restart. The two gas films use the disc and new stars only, as the frames
omit the bulge. In both, each stellar particle represents a population.
Its age and metal mass fraction select [Bruzual & Charlot (2003)](https://www2.iap.fr/users/charlot/bc2003/index.html)
spectra with Padova 1994 tracks and a Chabrier initial mass function.
Stars formed during the run use their recorded birth times. The initial
disc and bulge have no model ages. They are assigned 5 and 10 Gyr
respectively at the start, then aged with the run. The youngest template
is used below 0.126 Myr. The catalogue reader checks the restart seal
and verifies stellar masses and birth times against every displayed frame.

[STScI WFC3/UVIS2 system throughputs](https://www.stsci.edu/hst/instrumentation/wfc3/performance/throughputs)
give the photon-weighted luminosities. We map F555W (V) to red, F438W (B)
to green and F336W (U) to blue. Their calculated pivot wavelengths are
530.79, 432.51 and 335.47 nm. For each filter with throughput T, the
band luminosity per Hz is

$$
\langle L_\nu\rangle =
\frac{\int L_\lambda(\lambda) T(\lambda)\lambda\,d\lambda}
     {c\int T(\lambda)\,d\lambda/\lambda}.
$$

The spectra are divided by the tabulated surviving stellar mass before
multiplication by the particle's locked mass. The calculation interpolates
log luminosity in log age and log metal fraction between Z = 0.008, 0.02
and 0.05. It checks a flat spectrum in frequency. All simulated particle
metal fractions are within the grid. The raw images are rest-frame
luminosities per area. Display gains are 1, 1.20 and 1.85 in RGB order,
with one asinh stretch of the brightest channel and fixed colour ratios.
The static maps use a Gaussian width of roughly half the projected
eighth-neighbour distance, binned from 32 to 200 pc. The gas movies use a
fixed 95 pc width. These intrinsic images and gas movies omit dust extinction,
nebular emission, telescope optics and detector noise. Blue knots are
unresolved young populations. The [dust comparison](DUST.md) uses the
same final stellar populations and brightness scale.

## Reproduction

The two REANA workflows each requested 16 CPUs and 4 GiB. One process used
16 Rayon threads. Each job wrote a restart at 5 Myr and continued from that
file. The [driver](../../../crates/galaxy-sim/examples/wind-disc.rs) was built
at `4dfb0568af0a758fe51f787164e18bfc8fda53ee` with Rust 1.101.0, locked
dependencies, the release profile and LTO disabled. Both jobs exited
successfully. The [record](evidence.json) gives the build, case and
file hashes. All 202 frame hashes, two histories and two final checkpoints
were verified after retrieval.

The tracked rows include the full driver fields, bar measurements,
two cell-size diagnostics and the SHA-256 of each frame. A replay of
the published table needs only Python. Regenerating the images needs
the archived frames, row files, column headings and restarts in directories
`RUNS/thermal` and `RUNS/kinetic`. The two public data files for
`FILTERS` are [UVIS.zip](https://www.stsci.edu/files/live/sites/www/files/home/hst/instrumentation/wfc3/performance/throughputs/_documents/UVIS.zip)
and the [BC03 Padova 1994 Chabrier archive](https://www.bruzual.org/bc03/Original_version_2003/bc03.models.padova_1994_chabrier_imf.tar.gz)
saved as `bc03.tar.gz`. The reader verifies both hashes without extracting
or executing third-party code. Use Python 3.12 with NumPy, SciPy, Pillow,
Matplotlib and Astropy for the following commands in this directory.

```sh
python3 summary.py rows
python3 measure.py RUNS rebuilt
diff -r rows rebuilt
python3 history.py rows history.png
python3 starlight.py RUNS FILTERS images
python3 bands.py images
python3 movie.py RUNS flows FILTERS
python3 movie.py RUNS outward FILTERS --outward
for view in flows outward
do
  ffmpeg -framerate 6 -i "$view/disc-%04d.png" -an -filter:v fps=24 \
    -c:v libx264 -crf 16 -preset slow -pix_fmt yuv420p -movflags +faststart "$view.mp4"
done
```

The two MP4s repeat each measured epoch four times for playback at 24 fps.
The FITS files contain three linear planes per view rebinned to 25 pc
per pixel. Their display PNGs have no detector calibration. The project
does not redistribute the two external model archives.
