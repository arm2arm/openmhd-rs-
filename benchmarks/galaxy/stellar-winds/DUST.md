# Dust in the two 500 Myr disc images

[Watch both discs evolve from 0 to 500 Myr](DUST_MOVIE.md)

The longer path through the disc hides much of the bright central light.
Viewed edge-on, the wind run loses 72% of its direct F555W light and the
thermal run loses 67%. Both lose about 26% face-on. These numbers describe
a dust prescription applied to one matched pair of isolated galaxies.
The simulations evolve gas metals and star formation. They do not evolve
dust grains.

![Mock Hubble images with dust, face-on and edge-on](../../../docs/images/stellar-winds/dust.png)

## Fraction of the direct stellar light removed

Each entry uses the ratio of summed linear luminosities with and without
dust in the same image. All panels span 30 kpc horizontally. The face-on
field spans 30 kpc vertically and the edge-on field spans 10 kpc.
F555W, F438W and F336W map to red, green and blue. The stellar populations,
smoothing and display stretch are identical to the [intrinsic images](README.md#mock-hubble-colours).

<!-- replay: python3 dust_table.py dust.json -->
| Feedback | View | F555W lost | F438W lost | F336W lost | F555W attenuation (mag) |
|---|---|---:|---:|---:|---:|
| With winds | Face-on | 25.9% | 31.3% | 37.7% | 0.325 |
| With winds | Edge-on | 71.8% | 77.2% | 82.7% | 1.373 |
| Thermal only | Face-on | 26.0% | 32.2% | 41.8% | 0.327 |
| Thermal only | Edge-on | 67.4% | 73.5% | 80.6% | 1.216 |

![Edge-on before and after extinction, with the F555W loss map](../../../docs/images/stellar-winds/dust-edge.png)

The lower maps show one minus the attenuated to intrinsic F555W ratio
in each pixel after smoothing. Pixels with intrinsic surface luminosity
below 1.6 × 10⁻⁹ L☉ Hz⁻¹ kpc⁻² are black in those maps. The integrated
measurements use all pixels. The wind run also changes the thermal budget
and the density threshold. The difference between the columns cannot be
attributed solely to the kicks.

## From gas metals to an image

1. **Dust assignment.** Following the gas selection in
   [Camps et al. (2016), §2.4.3](https://arxiv.org/pdf/1607.04402),
   assign 30% of each cell's metal mass to dust where the instantaneous
   star formation rate is positive or the temperature proxy is below
   8,000 K. For gas outside the star-forming phase we estimate temperature
   from specific internal energy with γ = 5/3 and a neutral primordial
   mixture of 76% hydrogen and 24% helium by mass. This assigns
   13.89 million M☉ to 7,423 cells with winds and 11.51 million M☉ to
   6,849 cells with thermal feedback alone. Nine and seven cells respectively
   qualify by temperature alone. The dust fraction is assumed and has
   not been calibrated for these runs.
2. **Foreground column.** Reconstruct the Voronoi mesh from every saved
   double-precision gas generator. All dusty cells are bounded inside the
   500 kpc box. Spread each assigned dust mass uniformly within its own
   cell. For each stellar population, [clip the ray](sightlines.py) from
   its 3D position against the neighbouring bisector planes. Sum density
   times foreground path length, including only the part ahead of the
   star in its own cell. The observer is at +z for the (x, y) map and at
   −y for the (x, z) map. Both use the old bulge centre of mass as origin.
3. **Spectrum.** Use the [Draine Milky Way model with R_V = 3.1](https://www.astro.princeton.edu/~draine/dust/dustmix.html).
   Divide the tabulated extinction cross section per H by 1.398 × 10⁻²⁶ g
   of dust per H. Interpolate log opacity in log wavelength. The opacity at
   550 nm is 34,577 cm² per gram of dust. For each BC03 template, multiply
   the spectrum by exp(−κ(λ) Σ_dust) before integrating over each full
   UVIS2 photon response. [Interpolate log transmission](dust.py) in log age,
   log metal fraction and log(1 + τ at 550 nm) on 481 optical depth samples
   from 0 to 50. The [fivefold movie](fivefold/README.md) keeps these nodes
   and adds 1,200 samples up to 250 for the denser sightlines. Apply this
   transmission to each population before projection.
   The original disc and bulge ages at the start are assumed to be 5 and
   10 Gyr. New stars use their own birth times.

The images show the direct stellar beam. Absorption and scattering out
of that beam both remove light. Scattered light entering the beam, dust
emission, extra obscuration in unresolved birth clouds, nebular emission,
telescope optics and detector noise are omitted. Stellar populations are
smoothed over 32–200 pc. The images cannot predict individual dust lanes
below the gas resolution or establish an observed extinction law.

## Checks and reproduction

[Measurements](dust.json) include the filter order, physical constants,
optical data hash and diagnostics. Both input checkpoints and final frames
match the [run record](evidence.json) and its frame indices. Reconstructed
dusty volumes agree with the saved single-precision volumes to within
6 × 10⁻⁸ relative. A separate nearest-generator calculation along
25 rays per view, spanning the lowest to highest columns, agrees to
within 10⁻⁸ M☉ kpc⁻² in all four views. Halving the optical depth
sampling changes log transmission at the omitted grid points by at most
0.0016. The zero-dust control reproduces the four original linear images
exactly. All attenuated pixels are finite, nonnegative and no brighter
than their original values.

Use the [same two final snapshots and photometry archives](README.md#reproduction).
Save [the optical table](https://www.astro.princeton.edu/~draine/dust/extcurvs/kext_albedo_WD_MW_3.1_60_D03.all)
as `mw31.dat`. The scripts check the input hashes. From this directory run

```sh
python3 starlight.py RUNS FILTERS images
python3 dust.py RUNS FILTERS mw31.dat images dusty
python3 dust_comparison.py images dusty
python3 bands.py dusty
python3 dust_table.py dusty/dust.json
```

The archive `dusty/WFC3-UVIS2-dust.zip` contains four RGB maps, two
comparison plates, twelve monochrome PNGs, four three-band FITS files,
the measurements and a reading guide. FITS planes store rest-frame
luminosity per Hz per square kpc at 25 pc per pixel, with positive
y or z up. The full RGB PNGs sample 12.5 pc per pixel. The saved pixel
spacing is finer than the physical smoothing scale.
