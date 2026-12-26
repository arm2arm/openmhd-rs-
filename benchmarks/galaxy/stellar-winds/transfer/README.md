# Scattered starlight and thermal dust emission

For the [matched 500 Myr discs](../PROTOCOL.md), scattering raises
face-on F555W light from 74.12% to **96.05%** of intrinsic light with winds
and from 74.00% to **91.55%** with thermal feedback. Viewed edge-on,
the corresponding totals are only **35.30%** and **38.83%**.
The energy absorbed by dust requires a separate calculation over the
whole sky and stellar spectrum.

![Direct, scattered and combined F555W light and bolometric thermal emission, with winds above and thermal feedback below](figure.png)

Each pair shows the same disc from +z and −y. The left three columns share
one logarithmic F555W scale. The right column integrates dust emission over
frequency. The display smooths each plane by one pixel. Measurements below
use the linear arrays before display smoothing.

[Equations, units and limitations](METHOD.md) · [Measurements and hashes](record.json) ·
[Updated stellar populations](POPULATIONS.md) · [First failed attempts](failed.json)

## Energy over all directions

This opt-in solver follows equal-luminosity packets through the actual
3D Voronoi cells, with anisotropic multiple scattering, dust heating,
thermal re-emission and IR reabsorption. It leaves the original simulation
and [direct-beam renderer](../DUST.md) unchanged.

Powers are in 10⁹ L☉, over 912 Å to 160 µm for stellar emission and
1 to 10,000 µm for dust. The omitted 91–912 Å stellar power is 2.85
and 3.51 billion L☉ respectively. Direct, scattered and IR escape sum
to the injected power before rounding. IR reabsorbed is an internal
exchange. Gross dust emission equals IR escape plus this internal term.

<!-- replay: python3 table.py record.json energy -->
| Feedback | Injected | Direct escape | Scattered escape | IR escape | IR reabsorbed | Stellar power absorbed |
|---|---:|---:|---:|---:|---:|---:|
| kinetic | 79.607 | 50.813 | 9.155 | 19.639 | 0.129 | 24.67% |
| thermal | 79.508 | 49.552 | 7.425 | 22.531 | 0.411 | 28.34% |

Every packet escaped in both main runs, including those absorbed again.
There were 729,072 and 803,341 elastic stellar scattering events.
Among 7,423 and 6,849 dusty cells, three and one received no packets.
The mass-weighted temperatures of the heated dust were 24.32 and 25.30 K.
The reconstructed equilibrium spectra peak in νLν at bin centres of
82 and 76 µm. For both discs the maximum cumulative discrepancy between
the sampled and reconstructed emission spectra was below 0.001 of gross
emission. A single equilibrium mixture cannot describe transient
small-grain heating, PAH features or grain-to-grain temperatures.

## What reaches each observer

Entries give aperture luminosity divided by intrinsic luminosity in the
same band and field. V, B and U denote F555W, F438W and F336W. The
first column of measurements uses the previous linear maps. The new
direct and scattered terms share a single BC03 spectral mixture. Their
sum gives the last three columns. The observer estimates are directional,
so summing the two cameras would have no energy-budget interpretation.

<!-- replay: python3 table.py record.json camera -->
| Feedback | View | Previous direct V | Direct V | Scattered V | Total V | Total B | Total U |
|---|---|---:|---:|---:|---:|---:|---:|
| kinetic | face | 74.12% | 74.12% | 21.93% | 96.05% | 91.97% | 85.33% |
| kinetic | edge | 28.23% | 28.24% | 7.06% | 35.30% | 29.42% | 23.27% |
| thermal | face | 73.99% | 74.00% | 17.55% | 91.55% | 86.64% | 76.72% |
| thermal | edge | 32.63% | 32.64% | 6.19% | 38.83% | 32.23% | 24.39% |

Against the previous direct fraction, the largest difference across
all 12 combinations is 0.078 percentage points or less. The sum of
absolute direct-image differences divided by the summed previous
image is 0.56–1.37% with rounding. The [method](METHOD.md) explains
the interpolation change and the different spatial sampling of the
direct and scattered light.

## Noise, controls and open limits

Main runs use 2,400,000 packets (seed 93241), pilots 300,000 (38191).
The first three measurements below are standard errors of aperture
scattered fractions from 12 consecutive equal-size batches in the main
run. The last is the largest absolute pilot-to-main change across the
three bands. All values are percentage points of intrinsic light.

<!-- replay: python3 table.py record.json noise -->
| Feedback | View | V error | B error | U error | Largest change |
|---|---|---:|---:|---:|---:|
| kinetic | face | 0.112 | 0.166 | 0.289 | 1.371 |
| kinetic | edge | 0.092 | 0.094 | 0.200 | 0.306 |
| thermal | face | 0.059 | 0.138 | 0.166 | 1.103 |
| thermal | edge | 0.068 | 0.063 | 0.108 | 0.364 |

The global absorbed fraction changes by 0.072 and 0.012 percentage
points respectively. At 250 pc per pixel the sum of absolute changes in
scattered light is **51–112%** of the main scattered signal, depending
on band and view. Coarse image morphology and aperture sums are more
useful than individual pixels. Batch errors omit physical systematics.
The evolving dust temperature couples consecutive packets, so the
thermal batch spread in the JSON is descriptive only. No spatial
or wavelength refinement, inter-code comparison, repeated galaxy
realisation or observational calibration was performed. These two
feedback prescriptions differ in several ways. The pair cannot isolate
the effect of kicks.

Four [analytic fixtures](checks.c) ran as separate REANA workflows.
Vacuum preserved 200,000 packets. The unit cube gave 0.50514 absorption
for an expected 0.50341. Elastic scattering gave mean cosine 0.60034
for input 0.6, the forward first-scattering estimate was 3.463 against
3.476, and every packet escaped without heating. The grey-emitter
temperature was 25.00658 K against 25.00689 K from Stefan–Boltzmann.
The measured emission CDF differed by at most 0.00310. These are bounded
engineering checks. The first four galaxy workflows failed on a negative
chord after passing the axial checks. Their logs did not localize the
chord. Bounding the walk to the measured dusty extent and repeating
the controls resolved the failure without relaxing the chord limit.
The largest axial column error for all stars and both eyes was
1.20 × 10⁻¹⁸ g cm⁻² or less.

## Reproduce

Run from this directory. Use a fresh private scratch directory and
prefix. See [the parent inputs](../README.md#reproduction) and
[the Draine table](../DUST.md#checks-and-reproduction). Under `DATA`,
supply `{kinetic,thermal}/frames/{restart.bin,frame-0100.bin}`,
`photometry/{bc03.tar.gz,UVIS.zip}`, `dust/inputs/mw31.dat` and
the four original `{case}-{view}.npz` files in each of `hst/` (intrinsic)
and `dust/` (direct). All reference maps are linear, 12.5 pc per pixel.
The reduction checks the published transmission ratios.

Use Python 3.12 with NumPy, SciPy, Pillow and Matplotlib and the project's
configured REANA client. The measured preparation used Python 3.12.13,
NumPy 2.5.5, SciPy 1.18.1, Pillow 13.0.0 and Matplotlib 3.11.2.
The parent files were taken from `18f7629f7dc274da0c47359c3bd996251033b063`.
The serial C11 kernel uses only libc and
libm. There is no external transfer solver or imported transfer code.
The REANA script resolves the pinned image from the existing case runner.
Each workflow requests one CPU and 2 GiB and uses one process. The
recorded CPU cgroup quota was unlimited, the memory limit 2 GiB.
The workflow compiles with Ubuntu GCC 11.4.0 and
`-std=c11 -O3 -Wall -Wextra -Werror`. The transient binary exchange
uses little-endian 32-bit integers and IEEE binary64 with the layout
in `prepare.py` and `transport.c`. Use trusted, hash-checked scenes.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
python3 -B prepare.py "$DATA" "$WORK" kinetic
python3 -B prepare.py "$DATA" "$WORK" thermal
python3 -B campaign.py checks "$WORK" "$PREFIX"
python3 -B campaign.py fetch "$WORK" "$PREFIX"
# Repeat fetch until all four have finished and receipts are verified.
python3 -B campaign.py run "$WORK" "$PREFIX"
python3 -B campaign.py fetch "$WORK" "$PREFIX"
# Repeat fetch through completion of both resolutions for both discs.
python3 -B reduce.py "$DATA" "$WORK" "$PREFIX" "$WORK/final"
python3 -B figure.py "$WORK/final/main" "$WORK/comparison.png"
python3 -B table.py "$WORK/final/record.json" energy
```

The measured prefix was `wdt-p2b-261226`. The client wrapper option
`--helper FILE` accepts a private Python launcher forwarding client
arguments. Workflows launch concurrently within each phase, with the
four successful checks and matching source hashes required before
the real cases. Full input, result, compiler, execution and NPZ hashes
are in the [record](record.json). Inputs and scratch files remain private.

## Output contract

Under each of `pilot/` and `main/`, `{case}-{view}.npz` has the project
key `lnu_per_kpc2` for direct plus scattered light, the three separate
`{intrinsic,direct,scattered}_lnu_per_kpc2` planes, and
`{direct,scattered,thermal}_lsun_per_kpc2` for frequency-integrated
camera estimates. Multiply image sums by 0.25² kpc². Shapes are
120 × 120 or 40 × 120, with a final axis of three for UVIS2, in
F555W, F438W, F336W order. Positive y or z is up. No display gains
enter the measurements.

`{case}-thermal.npz` holds cell sites (kpc), dust masses (M☉),
temperatures (K), absorbed stellar and reabsorbed IR powers (L☉),
thermal frequency centres and widths (Hz), opacity (cm² g⁻¹), bin edges
(µm), sampled emitted, reconstructed and escaping bin powers (L☉)
and escaping bin-mean luminosities per Hz. The `blocks` array stores
raw counters and observer sums in packet units, ordered as in
`transport.c`. See [custom sources](POPULATIONS.md) to substitute
other populations without editing the solver.
