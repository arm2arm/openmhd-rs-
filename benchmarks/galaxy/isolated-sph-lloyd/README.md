# An isolated gas disk with SPH and predictive Lloyd motion

[Watch both disks evolve (MP4)](media/isolated-disk.mp4) · [Initial state](media/disk-000.png) · [1.5 Myr](media/disk-001.png) · [72 Myr](media/disk-048.png) · [144 Myr](media/disk-096.png)

The [higher-resolution comparison](fivefold/README.md) follows 32,000 SPH
particles and 32,000 Lloyd cells for 288 Myr with adaptive local timesteps.

[![Gas at 72 Myr. The left panel shows SPH particles, the right panel the measured Voronoi polygons.](media/disk-048.png)](media/isolated-disk.mp4)

The same 3 billion solar masses of gas rotate in a fixed halo for **144 Myr**.
At 6 kpc the two calculations agree in mean orbital advance to within 0.003
turns. The disks wind up from a seeded two-arm perturbation. The arms are
imposed at the start and shear with the flow. This is a comparison of gas
methods in a thin disk, with no companion, self-gravity, live halo, stars,
cooling, feedback, magnetic field or cosmological expansion.

The Lloyd mesh followed the gas with a mass- and time-weighted RMS velocity
correction of 3.65 km/s. It kept the cells better centered and closer to their
initial masses than a second mesh moving at the gas velocity alone. **SPH
kept each particle's mass exactly fixed.** The two mesh calculations
exchanged gas through moving faces. Comparing their mass profiles with SPH
gives a different ranking from comparing their centering.

## What the simulations measured

All three 6,400-element runs used 576 global steps of 0.25 Myr.
The 97 frames share one physical clock, viewing direction, 28 kpc field,
5 kpc bars and logarithmic density scale. The full domain is 36 kpc wide.

| Quantity | SPH | Lloyd mesh | Uncorrected mesh |
| --- | ---: | ---: | ---: |
| Turns of IDs starting at 5.5–6.5 kpc | 0.67534 | 0.67293 | 0.67584 |
| Final mean azimuthal speed in that annulus, km/s | 172.12 | 172.52 | 172.43 |
| Final half-mass radius, kpc | 5.442 | 5.402 | 5.439 |
| Largest absolute relative mass drift | 0 | 9.33e−15 | 1.07e−14 |
| Relative change in angular momentum about the center | −6.98e−6 | −1.11e−4 | +2.46e−4 |
| Relative change in kinetic + internal + halo energy | +5.74e−7 | −1.84e−4 | +1.80e−4 |
| Minimum mass, solar masses | 149.24 | 124.91 | 87.16 |
| Minimum surface density, solar masses/kpc² | 712.20 | 637.37 | 637.37 |
| Minimum vertically integrated pressure, solar masses/Myr² | 12.03 | 11.41 | 11.41 |
| Final RMS generator offset in units of √area | — | 0.02956 | 0.20449 |
| Half the sum of absolute mass changes since initialization / total | 0 | 5.90% | 13.10% |
| Same measure summed over successive steps | 0 | 26.63% | 29.28% |

![Measured radial profiles, generator offsets and changes of mass by ID](media/profiles.png)

The initial mass-weighted RMS offset was 0.00857 on both meshes. Under
shear, the Lloyd result finished **85.5% lower** than uncorrected advection
and averaged 73.3% lower over time. Relative to the fluid prediction on
each individual step, with the same opening mass weights, 480 of 576
corrections improved the RMS and 96 did not. The mean before and after
values were 0.03534 and 0.03506. The peak velocity correction anywhere,
including the hot atmosphere, was 35.05 km/s. The cap was chosen for this
experiment. No claim is made that it optimizes tracking.

Each mass-change measure uses one half of the sum over IDs divided by total
gas mass. The step sum counts repeated changes and misses exchanges that
cancel within an individual cell. It is a lower bound on cumulative gross
transfer. Generator labels follow geometry, so matching an ID does not track
the same material. At 144 Myr the initial-mass-weighted RMS distance of
corresponding SPH particles and Lloyd generators was 0.531 kpc.

### Radial comparison and sensitivity

Deposit each entire mass at its particle position or cell centroid. For
each 1 kpc annulus compare the fraction of total mass. The first column
below is half the sum of absolute differences of these fractions, including
the outer atmosphere. The second is the maximum absolute difference in
enclosed mass fractions over all sampled radii, without binning.

| Pair | Annular difference | Maximum enclosed difference |
| --- | ---: | ---: |
| SPH and Lloyd, initial, 6,400 each | 0.058% | 0.516% |
| SPH and Lloyd, final, 3,136 each | 6.18% | 3.66% |
| SPH and Lloyd, final, 6,400 each | 3.93% | 1.62% |
| SPH and Lloyd, final, 6,400 each with half steps | 2.92% | 1.42% |
| SPH and uncorrected mesh, final, 6,400 each | 2.65% | 1.47% |

The uncorrected mesh was closer to SPH on both final profile measures at
the main timestep. Individual annuli can differ appreciably. For example,
between 1 and 2 kpc SPH gives 27.36 and Lloyd 21.87 solar masses/pc².
Halving the timestep changed the Lloyd annular fractions by 1.67% in the
same norm. The two resolutions and two timesteps give sensitivity checks,
not a convergence order or proof of physical equivalence.

[Full measurements](measurements.json) · [Annular densities in solar masses/pc²](profiles.csv) · [Time histories and primary snapshots](records/) · [Workflow and file hashes](provenance.json)

## Physical and numerical choices

- The [driver](../../../crates/galaxy-sim/examples/isolated-disk.rs) uses
  double precision in kpc, Myr and solar masses. The static halo has
  Φ(R) = V² ln(1 + R²/b²) / 2 with V = 185 km/s and b = 2.2 kpc.
  The two gas methods use the same planar acceleration, ideal-gas law
  P = (γ−1)Σu and γ = 5/3. The square has reflecting walls at ±18 kpc.
  The low-density atmosphere and walls approximate isolation. Wall
  pressure can torque the gas. Linear momentum is subject to halo forces.
- Both calculations start with the same staggered, smoothly twisted sites,
  masses, velocities and specific internal energies. Their sampling
  densities differ because one uses a kernel sum and one uses a cell area.
  Write s² = R² + b². The cold component has a softened exponential
  exp(−s/3.6) and a logistic taper centered at 11.8 kpc of width 0.58 kpc.
  Multiply it by 1 + 0.58 R²/(R²+3) cos(2φ + 2.35 ln(1+R²/6.25)),
  with distances in kpc. The atmosphere contributes 4e−5 (15²+b²)/s²
  before overall normalization. Set pressure from the cold sound speed
  of 18 km/s and an atmospheric P/Σ = V²/2. Set rotation by the
  axisymmetric radial pressure balance before imposing the perturbation.
  The initial two-arm disk is deliberately out of exact equilibrium.
- [SPH](../../../crates/galaxy-sim/examples/isolated_disk/sph.rs) sums a
  normalized 2D cubic spline, including the self term, with fixed h equal
  to 1.5 sample spacings (0.675 kpc in the movie) and support 2h. Real
  pairs receive opposite pressure forces proportional to
  −mᵢmⱼ (Pᵢ/Σᵢ² + Pⱼ/Σⱼ² + Πᵢⱼ) ∇ᵢW. The approaching-pair viscosity
  uses α = 0.25, β = 0.5 and denominator r² + 0.01h². The thermal
  update includes pressure work and half the dissipation per side.
  Explicit midpoint integrates velocities, energies and positions.
  Mirrored particles supply the wall interaction. No particle recentering
  or mass adjustment occurs during the evolution.
- The [moving gas solver](../../../crates/galaxy-sim/src/gas.rs) uses
  one flat, 1 kpc deep layer. Its vertical faces are rectangles, so face
  area divided by the depth gives the edge length. Each step applies a
  halo half kick at the generators, then predicts all sites together by
  fluid advection. A wall guard keeps sites 0.0001 kpc inside the box.
  Rebuild the Voronoi mesh there. For each predicted position p and its
  predicted centroid c, add (c−p) limited in length to 0.20 cₛ Δt.
  This is one [predictive Lloyd pass](../../../docs/galaxy/LLOYD_REGULARISATION.md).
  The control sets the cap to zero. Both replace the prepared default
  steering velocities before the step. The new velocities determine
  the two moving-face HLLC evaluations, the accepted mesh and the
  conservative swept-volume correction. Finish with a halo half kick.
  No thermal floor or entropy substitution is enabled. No step was
  rejected in the seven full runs.
- The [diagnostics](../../../crates/galaxy-sim/examples/isolated_disk/output.rs)
  use particle positions or volume centroids for angular momentum and halo
  potential energy. This gives a small initial difference even with
  identical site velocities. Turns use unwrapped particle or generator
  angles at each output, weighted by initial mass. The final speed uses
  the masses currently in the annulus. Magnetic divergence is inapplicable.

## Replay the movie without evolving the gas

From the repository root, with Python 3.10+, NumPy, SciPy, Pillow,
Arial or DejaVu Sans and FFmpeg with libx264, run

```sh
d=benchmarks/galaxy/isolated-sph-lloyd
python3 -B "$d/movie.py" "$d/records/sph.xz" "$d/records/lloyd.xz" results/disk-media --movie
python3 -B "$d/profiles.py"  # requires Matplotlib, writes media/profiles.png
```

The [renderer](movie.py) checks matching output times and common starting
positions, velocities and masses. It deposits SPH masses on a padded grid
and convolves with the simulation kernel. It colors the nearest-generator
regions by measured cell density and draws the **exported face segments**
at that time. The dots are the actual SPH particles. The movie has 97 H.264
frames at 1920 × 1080 and 12 fps, with no interpolated stages. The
first, middle and last stills replayed byte for byte from the compressed
records on the original Mac. Fonts and encoder versions affect pixels.

After XZ decompression the little-endian snapshot stream starts with
`DISK0001` and a u32 count. Each frame has f64 time, one row of nine f32
values per ID (site x, y, velocity x, y, mass, Σ, P, centroid x, y),
then a u32 internal edge count followed by four f32 coordinates per edge.
Positions are relative to the center. SPH records zero edges. Only the
visualization export uses f32. The step summaries retain f64 precision.

## Repeat the REANA runs

The frozen source is `1055c3a699e63a22fa522a09ae33084be0a01551`.
The [record](provenance.json) identifies build job 612975, the source
archive, both Linux executables, environment digest, all commands, workflow
IDs, UTC times, requested resources and output hashes. The four resource
lines are architecture, nproc, cpu.max and memory.max. The client recorded
nproc = 1 and cpu.max = max 100000 even on the four-CPU requests. Do not
infer a measured four-core speedup. The SPH pair loop is serial.

Use a Linux x86_64 checkout containing that commit, Rust 1.101.0, locked
dependencies in the Cargo cache, and a configured REANA client with access
to the project's pinned environment. The build uses up to eight jobs.
The [launcher](replay.py) submits one workflow per case concurrently
within each phase. It runs no tests or evolutions locally.

```sh
d=benchmarks/galaxy/isolated-sph-lloyd
python3 -B "$d/replay.py" results/disk-repeat
python3 -B "$d/measure.py" results/disk-repeat/main results/disk-repeat/analysis
python3 -B "$d/movie.py" results/disk-repeat/main/sph/out/snapshots \
  results/disk-repeat/main/lloyd/out/snapshots results/disk-repeat/media --movie
```

Each of the three exact Rust tests passed separately on REANA (1 CPU,
2 GiB). They check the shared initial state and planar geometry, pressure
pair momentum, work and boost invariance, and the live Lloyd update with
mass conservation. Both short previews then passed, followed by seven
separate full runs (4 CPUs, 4 Rayon threads, 2 GiB each, other thread
pools at one). The two previews exactly match the first two records of
their full histories. All input and result digests were checked against
receipts. The portable launcher was checked in `--prepare-only` mode with
`--binaries` pointing to the verified executables. All twelve staged scripts,
input payloads and workflow specifications matched the original submissions.
The full runs used the original private submission helper. This scoped
experiment does not run the entire workspace test suite or change any
project acceptance gate.
