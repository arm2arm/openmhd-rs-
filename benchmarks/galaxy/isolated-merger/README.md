# Isolated encounter pilot

A separate non-expanding 2D gas experiment with live 3D halos.
Each galaxy has exactly 10,000 equal-mass isothermal gas cells and
10,000 equal-mass collisionless particles. Positions, time and mass
are in kpc, Myr and solar masses. The gas represents an idealized
massive disk. There are no stars, bulge, cooling network, magnetic
field, cosmological boundaries or cell creation.

Use an [NFW halo](https://doi.org/10.1086/304888) truncated at
216 kpc with concentration 11 and mass 1.12 × 10¹². Draw stratified
enclosed-mass quantiles, random orbital planes and paired reflections.
Use circular velocities in the approximate enclosed spherical mass.
The coplanar exponential disk has mass 5 × 10¹⁰, scale 3.5 kpc, outer
radius 24 kpc and sound speed 22 km/s. Set rotation from the smoothed
initial radial acceleration and pressure support. Adopt an initial
separation of 780 kpc with radial and transverse speeds −110 and
25 km/s. These are choices for a bound experiment at the scale of
[the Local Group](https://arxiv.org/abs/1205.6864). The real encounter
[remains uncertain](https://arxiv.org/abs/2408.00064).

Use isolated reciprocal quadrupoles with compact spline softening
(1.1 kpc Plummer-equivalent), two half gravity impulses and two
drift–pressure–drift gas substeps. Constrain gas to the midplane.
Pressure is based on the [Voronoi particle equations of Heß & Springel](https://arxiv.org/abs/0912.0629),
equation 8. Limit the transverse face factor to 0.5, intersect cells
with a 1.5 kpc disk around each site at the free surface and use
area plus (0.03 kpc)² in pressure. Add a bounded compressive impulse.
Thermalized energy leaves the isothermal model. Each shared face
updates both neighbors with opposite signs. The pressure and gravity
approximations make this an exploratory calculation, separate from
the finite-volume MHD and cosmology qualification campaigns.

## Reproduce the movie from a clean checkout

Use the separate MPI example `isolated-merger` in
[`apps/openmhd-mpi`](../../../apps/openmhd-mpi/examples/isolated-merger.rs).
It generates both disks and halos internally. The `coupled-box` example
evolves a different, periodic cosmological problem. The
[3D moving MHD driver with individual timesteps](../../m4/moving-bins/RESULTS.md)
also has a different time integrator. Here the moving gas sites define
a planar Voronoi tessellation with two **fixed** 1 Myr pressure substeps
per shared 2 Myr gravity interval. All gas cells participate each time.

### Start with a short check

Run at the repository root with Rust 2024 support, Cargo, Python 3.9+
and an MPI installation that provides `mpicc`, development headers,
`mpiexec` and libclang for the Rust MPI bindings. Allow Cargo to fetch
locked dependencies on the first build. Use a fresh output directory.

```sh
d=benchmarks/galaxy/isolated-merger
python3 -B "$d/reproduce.py" merger-smoke --smoke
```

This tests and builds the release example, launches two MPI ranks
with one worker each, checks the first three frames through 40 Myr,
and repeats steps 11–20 from the step 10 snapshot. A run stops at
the first verification error. Inspect `primary/solver.log` and
`restart/solver.log` in that output directory. A digest mismatch
can reflect the compiler, platform math or MPI layout. Keep the
reference unchanged when investigating differences.

### Evolve through 10 Gyr and render

Install NumPy, SciPy, Pillow, FFmpeg with libx264 and DejaVu Sans
(regular and bold). Set `PLOT_FONT_DIR` to the directory containing
`DejaVuSans.ttf` and `DejaVuSans-Bold.ttf` when needed. Reserve
about 1.1 GB for snapshots plus space for the build and movie.

```sh
python3 -B "$d/reproduce.py" merger-run --render
```

The [launcher](reproduce.py) keeps **two MPI ranks** throughout.
The original 96 cores meant two ranks of 48 Rayon workers. The
continuation used two ranks of 24. A 96-rank job changes the force
reduction and the continuation explicitly requires two ranks.
Inside a Newton allocation with two tasks and 16 CPUs each, use
`--slurm --workers 16`. To reuse a tested executable, pass
`--binary /absolute/path/to/isolated-merger`. The output directory must
be visible to both ranks. Omit `--render` for compute-only nodes.

The primary run uses arguments `THREADS 2 6000 2 10 0.4` and stops
at step 3850 under the registered coalescence criterion. The helper
checks all 386 frames and replays the final ten steps before restarting
at 3850 with `THREADS 2 5000 2 10 0.4 --follow-remnant FRAME`.
It verifies the 116 continuation frames including the shared endpoint.
A fresh checkout contains the [published video](../../../docs/images/isolated_merger_20261213/merger.mp4)
and per-frame digests. The 501 unique binary snapshots are generated
locally. There is no dependency on historical job numbers, log files,
a private registry ZIP or a pre-existing simulation directory.

### Render two existing snapshot directories

```sh
python3 -B "$d/reproduce.py" merger-video --frames merger-run/primary merger-run/continuation --render
```

This mode needs no Rust build or MPI launcher. It checks every snapshot
against the two published SHA-256 lists, verifies that both copies of
step 3850 agree and writes `merger-video/media/merger.mp4`. The
scientific check compares frame contents before encoding. The 1920 × 922
master and the scaled 1600 × 768 blog video have different byte streams.
Font and encoder versions also affect rendered pixels.

## Checks specified before running

Run the Rust geometry, mass-profile and force tests. Measure the
isolated disk through at least 500 Myr and require its gas half-mass
radius to stay within 25% of its initial value, the halo within 15%.
Check 256 exact softened sums at the beginning and end of each run.
Require relative force L2 below 3%, exact pair coverage, force
imbalance below 10⁻¹⁰, in-plane center-of-mass drift below 10⁻⁵ km/s,
positive finite areas, finite states, and matching per-frame digests
on all ranks. Stop on failure. Compare a shorter timestep separately.

Follow each progenitor's gas and halo independently by repeatedly
retaining the nearest half of the labeled population to its mean,
stopping below 257 tracers. Require both gas centers within 5 kpc
and halo centers within 10 kpc continuously at sampled times over
750 Myr. This is a sustained coalescence diagnostic. Inspect the
images and late-time separation history for surviving double cores.
A relaxed equilibrium remnant would require further measurements.

## Follow-up after the 7.70 Gyr stop

The original core criterion passed, but the last gas map contains a
second compact knot about 10 kpc from the common centre. Extend the
same orbit to 10 Gyr to follow its fate. This is a separate, post hoc
diagnostic. Preserve the original outcome. Use the verified 7.68 Gyr
state to reproduce the next ten steps in full before continuing the
7.70 Gyr state. Require both files to match byte for byte. Run the same
two ranks on one 48-core node, with 24 threads and 48 deterministic
partial sums per rank. The restart reads the fixed masses in original
label order and checks both the hash and the step metadata.

Measure the strongest secondary gas concentration outside 5 kpc using
a 50 kpc square centred between the two tagged gas cores. Use a 0.25 kpc
histogram with Gaussian smoothing of 0.75 kpc. Count each progenitor's
gas and halo members within 2 kpc of this peak and the midpoint.
Distinguish a gas clump from a surviving second massive halo. Check
whether the secondary aperture contains less than 5% of the gas over
the final 750 Myr of samples. This does not establish relaxation.

## Results from 12 December 2026 UTC

[Movie](../../../docs/images/isolated_merger_20261213/merger.mp4) ·
[Blog and downloadable data](https://arm2arm.github.io/blog/openmhd-rs-development-progress-report.html#encounter) ·
[First passage](../../../docs/images/isolated_merger_20261213/snapshot-203.png) ·
[7.70 Gyr](../../../docs/images/isolated_merger_20261213/snapshot-385.png) ·
[10 Gyr](../../../docs/images/isolated_merger_20261213/snapshot-500.png)

| Stage | Time (Gyr) | Gas centers (kpc) | Halo centers (kpc) |
| --- | ---: | ---: | ---: |
| Initial | 0 | 780 | 780 |
| First passage | 4.06 | 31.75 | 31.34 |
| Subsequent maximum | 4.98 | 178.54 | 179.33 |
| Start of sustained proximity | 6.94 | 1.66 | 3.31 |
| Original stop | 7.70 | 0.14 | 0.32 |
| Extended endpoint | 10.00 | 0.02 | 0.28 |

The [96-core encounter and controls](../../../tests/reference/isolated_merger/40499f827a/review.json)
met the original thresholds. Two ranks with 48 threads each took
453.661 seconds for 3,850 steps. All 39 outputs from 6.94 to 7.70 Gyr
met both distance thresholds. The initial and final force comparisons
had relative L2 errors of 0.596% and 0.225%. The largest normalized
force imbalance was 5.40 × 10⁻¹⁶ or less. The maximum in-plane bulk
drift was 7.75 × 10⁻¹³ km/s or less, and the maximum fractional change
in axial angular momentum was 3.86 × 10⁻⁶ or less.

At 7.70 Gyr the strongest off-center 2 kpc aperture held 2,048 gas
cells and 15 halo particles. The central aperture held 12,719 and 203.
The [48-core continuation](../../../tests/reference/isolated_merger/40499f827a/continuation.json)
replayed the restart and reached 10 Gyr in 346.832 seconds of evolution.
It added 115 unique frames. The final sampled force error was 0.400%.
Both core criteria and the subsequent 5% aperture criterion held at
every output from 8.14 Gyr on. The off-center fraction peaked at 1.625%
in the final 760 Myr and ended at 229/20,000. The peak can change
identity between outputs. Both final separations lie below the 1.1 kpc
gravity softening. The result supports sustained coalescence. The
calculation cannot resolve the final separation or establish equilibrium.

![Separation history and control](../../../docs/images/isolated_merger_20261213/history.png)

**The isolated disk contracts strongly.** The short isolated controls
at 2 and 1 Myr steps stayed within 19.2% of the starting gas half-mass
radius and 1.3% for the halo. Over 7.70 Gyr the control gas radius fell
from 5.83 to 1.61 kpc, already reaching 2.20 kpc by first passage.
The control halo radius went from 75.51 to 76.35 kpc. At 10 Gyr in
the pair, 45.165% of gas cells are below the regularization area.
The central density cannot be attributed solely to the interaction.
A stable long-duration isolated disk and resolution study are needed
before using these runs to interpret galaxy formation.

### Reduce the original Slurm logs and controls

These historical audit scripts expect the original job IDs, run logs,
snapshot directories and collected `config.json` metadata. The
[portable launcher](#reproduce-the-movie-from-a-clean-checkout) above
reproduces the movie separately from this seven-job audit.

The [primary history](../../../tests/reference/isolated_merger/40499f827a/history.csv),
[continuation](../../../tests/reference/isolated_merger/40499f827a/continuation.csv)
and [apertures](../../../tests/reference/isolated_merger/40499f827a/apertures.csv)
contain physical units in their column names. To reduce the original
outputs, use the directory with the seven Slurm logs `pair-1698.log`
through `pair-1704.log`. The two evolution directories `pair-1702`
and `pair-1704` hold `config.json` and the ordered `frame-*.bin` files.
The raw snapshots are retained separately from the compact records.
From this directory, set RAW, DEST and MEDIA to the input, reduced data
and figure directories. Use NumPy, SciPy, Matplotlib, Pillow and FFmpeg.
Set PLOT_FONT_DIR to the DejaVu Sans font directory if needed.

```sh
python3 -B review.py "$RAW" "$DEST"
python3 -B follow.py "$RAW" 1704 "$DEST"
python3 -B plot.py "$DEST" "$MEDIA"
python3 -B render.py "$RAW/pair-1702" "$MEDIA" --continuation "$RAW/pair-1704"
```

The movie uses all 501 unique outputs at 16 fps with no interpolation.
The published H.264 copy scales the 1920 × 922 master to 1600 × 768.

### Software checks

The [REANA records for ba02647140](../../../tests/reference/isolated_merger/ba02647140/checks.json)
cover formatting, strict workspace and MPI Clippy, 847 passing workspace
tests, ten passing MPI tests and a separate debug restart. The ten mesh
tests ignored in the workspace run passed in separate release workflows.
These checks cover the implementation. The isolated-disk control is an
independent measurement of the model's limitations.
