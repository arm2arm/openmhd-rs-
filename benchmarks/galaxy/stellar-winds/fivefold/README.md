# How the vertical flow changes at fivefold sampling

The [original pair](../README.md) and its [registered repeat](../FIVEFOLD.md)
both form barred spirals. In the kinetic model, finer sampling raises
the mean rate of gas moving away from the plane from **0.2001 to 0.8331
solar masses per year**. Restricting the estimate to speeds above 50 km/s
gives **0.0664 and 0.0632**. The increase is in slower gas. More gas moves
toward the plane than away from it in all four runs. These are local
rates. They cannot establish how much gas escapes.

[Face-on and edge-on movies](https://arm2arm.github.io/blog/openmhd-rs-winds-hubble-dust-2026-12-27.html#next)
· [Measured histories](rows/) · [Direct light and state hashes](movie_rows/)

![Outward flow, inward flow, star formation and aligned bar amplitude in the two pairs](history.png)

Each column uses the same scales. The top panels use an inverse hyperbolic
sine scale with a linear width of 0.01 solar masses per year. The gold strip
marks the first 5 Myr interval in which the event count rises. No curves
are smoothed in time.

## What changes in the repeat

The initial gas and particle records match byte for byte within the new pair.
The disc still contains 50 billion solar masses of old stars and five
billion solar masses of gas. The fine sample has 750,000 dark matter
particles, 400,000 disc stars and 125,000 bulge particles. The 100,000
disc gas sites and 127,521 atmosphere sites give 227,521 initial gas cells.
Relative to the original run, the target gas mass falls from 250,000 to
50,000 solar masses and softening falls from 150 to 87.72 pc. The number
of random draws also changes. Two realisations at different resolutions
cannot demonstrate convergence.

We keep the same isolated gravity, reflecting gas walls, fixed axes and
500 kpc box. These are nonmagnetic discs without a central black hole.
The kinetic model reserves a quarter of prompt supernova energy. Doing
so changes the pressure law and the threshold for star formation from the
beginning. A funded pair receives opposite impulses. The launch rule
imposes no vertical preference.

**The first pulse precedes the kicks.** At 20 Myr the fine kinetic model
already has an outward rate of 13.92 solar masses per year. The first
nonzero count in each kinetic run occurs at 60 Myr. The estimate integrated
through 55 Myr accounts for 43.0% of the fine kinetic total. We cannot
attribute this early motion to direct kicks. The outward rate remains
higher in the kinetic model over 100–500 Myr. The later window and the
breakdown into five equal intervals were added after seeing the early
outputs. The primary comparison still uses all 500 Myr.

**How well do the cells sample the layers?** We sum mass times normal
speed divided by 0.5 kpc for centres within 15 kpc in radius and between
0.75 and 1.25 kpc above or below the plane. The share of the kinetic
outward estimate from cells whose cube root of volume exceeds 0.5 kpc
falls from 66.2% to 1.4%. This improves sampling. A cell can straddle the
edge of a layer, and a parcel can contribute more than once. We have no
independent measurement of the flux through a surface or of gas returning
after launch.

**Bars.** The aligned-ring amplitude first stays at or above 0.2 for
200 Myr starting at 280 Myr in the fine thermal model and 290 Myr with
kinetic feedback. The original times were 190 and 165 Myr. The timing
order reverses. The full aperture can select spiral structure, so the table
also gives the [aligned central measurement](../../bar/PROTOCOL.md).

## Paired measurements

The first seven rows and the last two are trapezoidal time means in solar
masses per year. The energy ledger counts the credit reserved, spent and
still carried by gas. The largest relative discrepancy is below the
registered 10⁻¹⁰ limit at each saved time. The corrected total energy
is a separate diagnostic and has a larger residual. The source skipped
cooling in 198 cell steps with kicks and 7 without at fine sampling.
See the [original definitions](../PROTOCOL.md) for all shared measurements.

<!-- replay: python3 report.py -->
| Quantity | 1× thermal | 1× kicks | 5× thermal | 5× kicks |
|---|---:|---:|---:|---:|
| Instantaneous SFR | 2.4522 | 3.0844 | 2.7572 | 3.1277 |
| Out above | 0.0029 | 0.1019 | 0.0006 | 0.3906 |
| Out below | 0.0054 | 0.0981 | 0.0010 | 0.4424 |
| Out on both sides | 0.0084 | 0.2001 | 0.0016 | 0.8331 |
| Out above 50 km/s | 0.0000 | 0.0664 | 0.0000 | 0.0632 |
| In on both sides | 25.4590 | 20.4716 | 4.8131 | 10.4783 |
| Net outward | -25.4506 | -20.2716 | -4.8114 | -9.6452 |
| Share out from cells wider than 0.5 kpc | 75.2% | 66.2% | 1.1% | 1.4% |
| Share in from cells wider than 0.5 kpc | 90.8% | 69.1% | 64.9% | 13.3% |
| Expected locked mass (10⁹ M☉) | 1.2486 | 1.5665 | 1.3993 | 1.5942 |
| Mass in new stars (10⁹ M☉) | 1.2635 | 1.5646 | 1.4012 | 1.6157 |
| Paired kicks | 0 | 4180 | 0 | 19416 |
| Kicked mass (10⁹ M☉) | 0.0000 | 1.1990 | 0.0000 | 1.5204 |
| Energy reserved to date (J) | 0 | 1.8212e+50 | 0 | 1.8535e+50 |
| Energy spent (J) | 0 | 6.9698e+49 | 0 | 8.8382e+49 |
| Energy pending (J) | 0 | 1.1242e+50 | 0 | 9.6963e+49 |
| Maximum relative wind imbalance | 0.00e+00 | 9.41e-15 | 0.00e+00 | 1.78e-14 |
| Maximum relative change in mass | 7.99e-15 | 4.22e-15 | 2.62e-14 | 4.04e-14 |
| Maximum relative change in corrected metals | 6.33e-14 | 7.34e-14 | 3.17e-13 | 3.28e-13 |
| Maximum relative change in corrected total energy | 1.54e-03 | 2.68e-04 | 3.45e-04 | 1.64e-04 |
| Maximum momentum ratio | 3.74e-07 | 3.74e-07 | 1.45e-07 | 1.20e-07 |
| Refused cell sources | 5 | 36 | 7 | 198 |
| Cloud mixing cell steps | 1490100 | 646877 | 5255415 | 2838395 |
| Steps | 1247 | 1162 | 1897 | 1797 |
| First sustained A₂ ≥ 0.2, all rings (Myr) | 135 | 135 | 255 | 260 |
| Final A₂, all rings | 0.376 | 0.370 | 0.342 | 0.295 |
| First sustained A₂ ≥ 0.2, aligned rings (Myr) | 190 | 165 | 280 | 290 |
| Final A₂, aligned rings | 0.376 | 0.370 | 0.342 | 0.295 |
| First nonzero kick count in a saved state (Myr) | none | 60 | none | 60 |
| Share of outward transport through 55 Myr | 0.1% | 0.2% | 97.1% | 43.0% |
| Out on both sides, 100–500 Myr | 0.0105 | 0.2483 | 0.0001 | 0.5655 |
| In on both sides, 100–500 Myr | 29.3631 | 21.5259 | 5.2176 | 10.8084 |

### Outward rate on both sides in solar masses per year

<!-- replay: python3 report.py intervals -->
| Myr | 1× thermal | 1× kicks | 5× thermal | 5× kicks |
|---|---:|---:|---:|---:|
| 0–100 | 0.0001 | 0.0070 | 0.0079 | 1.9033 |
| 100–200 | 0.0016 | 0.0707 | 0.0000 | 0.1041 |
| 200–300 | 0.0126 | 0.2219 | 0.0000 | 0.5178 |
| 300–400 | 0.0146 | 0.3307 | 0.0001 | 0.8398 |
| 400–500 | 0.0131 | 0.3700 | 0.0001 | 0.8005 |

## Direct starlight through the finer mesh

The [same three Hubble filters](../DUST_MOVIE.md) use the original BC03
stellar populations and the same foreground extinction law. These movies
use direct light. The separate scattering calculation, revised stellar
histories and detector model still refer to the original pair. The table
gives the fraction of direct F555W light removed before display.

<!-- replay: python3 report.py light -->
| Myr | Winds face-on | Winds edge-on | Thermal face-on | Thermal edge-on |
|---:|---:|---:|---:|---:|
| 0 | 0.0% | 0.0% | 0.0% | 0.0% |
| 5 | 21.1% | 70.4% | 20.3% | 66.0% |
| 50 | 19.8% | 75.7% | 19.3% | 72.9% |
| 100 | 22.5% | 75.7% | 21.5% | 73.5% |
| 200 | 23.0% | 77.7% | 22.5% | 74.7% |
| 300 | 24.0% | 77.0% | 24.9% | 74.3% |
| 400 | 24.9% | 76.2% | 26.8% | 73.6% |
| 500 | 25.4% | 75.7% | 28.1% | 73.5% |

At 435 Myr, 215 edge-on sightlines of the thermal model exceeded the
original maximum optical depth of 50 at 550 nm. The first rendering
attempt stopped there. Across all saved times, the largest depth was
62.04. We retained the original 481 samples and added 1,200 points
spaced uniformly in log(1 + depth) up to 250. We integrated the same
spectra and filter responses at the new points. No columns were clipped.

The [failure and checks](depth-check.json) include a REANA calculation
against exact monochromatic attenuation. The largest absolute error in log
transmission above 50 was 0.000087 in that control. With the actual spectra,
halving the grid density changes log transmission by at most 0.001585
at the omitted points, within the original 0.003 limit. All four original
500 Myr pictures and their aperture records replay byte for byte.

## Reproduce the comparison

The [sampling plan](../FIVEFOLD.md) predates the runs. Use its build
and two separate REANA workflows with the [driver](run.sh). The executable
is named `disc` there. The source at `fe362cd2f` was built with Rust 1.101.0,
locked dependencies, the release profile and LTO off. Each job requested
16 CPUs and 16 GiB. One process used 16 Rayon threads. The workflow
checks that the checkpoint at 5 Myr equals the saved restart before
continuing and repeats the check at 500 Myr. The [evidence](evidence.json)
records six preliminary controls, both jobs and the output hashes.

The initial gas and particle blocks match exactly within the fine pair.
The thermal file ends with a checksum after the bodies. The kinetic file
has a different version word and an additional wind record.
`initial.py` checks both file checksums and compares the complete common
payload. Its digest is `initial.common_sha256` in the evidence.

Use `RUNS/thermal` and `RUNS/kinetic` for the two downloaded `frames`
directories. Keep `history.tsv` from each workflow in that case directory
and strip the leading `frames/` from paths in each `snapshots.sha` to make
`checksums` there. The saved row files and the header also concatenate to
the history. The [table code](report.py) reconstructs the two histories,
frame manifests and checkpoint manifests from the committed rows. It
also verifies the original pair against its own evidence.

From this directory, the first three commands replay the tables with
standard Python. The plot needs Matplotlib. The remaining commands need
the raw outputs, the [population library and filter curves](../README.md#reproduction),
the [extinction curve](../DUST.md#checks-and-reproduction) and the
[image dependencies](../DUST_MOVIE.md).

```sh
python3 report.py
python3 report.py intervals
python3 report.py light
python3 history.py comparison.png
python3 initial.py RUNS
python3 ../measure.py RUNS rebuilt
diff -r rows rebuilt
for case in kinetic thermal
do
  python3 ../movie_columns.py RUNS RUNS cache "$case" 0 100 .
done
python3 ../dust_movie.py cache FILTERS mw31.dat maps --workers 4
python3 ../film_record.py collect RUNS cache maps light-rows .
diff -r movie_rows light-rows
python3 ../dust_film.py maps stars.mp4 --compact
python3 ../dust_film.py maps stars-measured.mp4 --compact --measured
python3 ../movie.py RUNS outward FILTERS --outward
python3 ../movie.py RUNS flows FILTERS
```

Encode the last two image series as in the
[original pair](../README.md#reproduction). The stellar movie samples
the simulated states every 5 Myr and interpolates positions and columns
between them. The measured version uses just the 101 saved states.
The gas movies show only measured states. The simulation snapshots,
model libraries and full-size movies are separate from this small archive.
