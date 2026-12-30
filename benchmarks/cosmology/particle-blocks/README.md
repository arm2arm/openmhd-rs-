# Adaptive short gravity for dark matter, stars and one black hole

**30 December 2026.** The short-range particle update passed a direct
six-body comparison, a time refinement check, and rank changes with
gas, stellar births and black-hole heat. In the [active box](runs.json),
four MPI ranks reproduced the undivided particle, gas, birth and force
fingerprints and the sink trajectory through two heating steps.
The manufactured boxes have no magnetic field. They do not measure
cosmic star formation, halo convergence or multi-node performance.

## What changes during one step

The new [particle clock](../../../crates/galaxy-sim/src/cosmic/particle_clock.rs)
uses the particles present at the start of an interval. Their initial
TreePM accelerations from collisionless matter determine the bins.
The faster member sets the cadence of a short pair, including a
star paired with dark matter or the black hole. Subtract the short
force's ordinary half-kick weights at both outer boundaries so those
pairs receive each impulse once. The long force and interactions with
gas stay on the original gravity step. The moving gas uses its Courant
limit. Births, seed assembly, accretion and feedback occur at the
synchronized endpoint. See the [integration sequence](../../../docs/galaxy/COSMIC_MPI.md)
and [registered limits](PROTOCOL.md).

Temporary IDs follow dark matter, then stellar birth order, then one
optional sink. The short-force tree redistributes particles at the
substeps. Each owner checks all returned IDs and masses before accepting
the new orbits. Rank zero supplies the sole sink and broadcasts its
position and momentum per mass. The block report combines counts by
species across ranks. A rejected trial leaves the box available for
retry, including the star catalogue and all source histories.

## Close orbits against direct summation

The [independent calculation](../../../crates/galaxy-sim/src/cosmic/particle_clock/tests.rs)
uses three dark particles, two stars and one sink in a periodic
50 comoving Mpc/h cube. They carry 90% of the mass, with a uniform
gas making up the rest. A pair crosses the periodic seam. This is
a manufactured gravity test in an Einstein–de Sitter background,
with H₀ = 100 in box units, ε = 0.5 comoving Mpc/h, TSC on 32³ cells
and opening angle zero.

A separate serial field evaluation sets the reference bins. Direct
sums use the minimum image, Gaussian smoothing length 1.5 mesh spacings,
cutoff at six smoothing lengths and a spline radius 2.8 ε. Integrating
the cubic spline shell by three-point quadrature on each polynomial
piece gives the enclosed mass. The kick and drift weights use the
analytic expansion integrals. The comparison ends before the common
closing kick. It tests short gravity with the same outer field.

From a = 0.25 to 0.250025 the bins were 2, 3, 1 for dark matter,
3, 1 for the stars and 3 for the sink. Positions agreed exactly.
The largest normalized difference in u = a times peculiar velocity was 2.98 × 10⁻¹⁵.
The net correction impulse divided by the sum of absolute input
momenta was 8.21 × 10⁻¹⁷ or less.

We then extended the drift to a = 0.25025. Each row gives the largest
component error over all six bodies against 1,024 equal direct intervals.

| Finest intervals | η | Position (comoving Mpc/h) | u (km/s) |
|---:|---:|---:|---:|
| 1 | 1 | 3.505 × 10⁻⁶ | 0.35931 |
| 8 | 0.00032 | 5.408 × 10⁻⁸ | 0.0057033 |
| 16 | 0.00008 | 1.352 × 10⁻⁸ | 0.0014256 |
| 32 | 0.00002 | 3.377 × 10⁻⁹ | 0.00035614 |

Both errors fell by factors of 4.00 to 4.01 per halving from 8 to 32.
Using 512 direct intervals gave ratios of 4.00 to 4.02. The gap between
the two direct references was below 0.30% of each finest error, under
the 1% limit. The largest position change between the single step and
32 intervals was 3.11 × 10⁻⁶ comoving Mpc/h for the stars and
2.12 × 10⁻⁶ for the sink. [All species and verdicts](refinement.json)
are archived. This concerns one drift with a fixed opening state.
The endpoint source update remains first order.

## MPI with stellar births and heating

The [active setup](../active-k08-clocks/PROTOCOL.md) has 16³ moving
gas cells and 16³ dark particles, with a repeated displacement of the
dark lattice. Bin 0 takes the full step, bin 1 takes two intervals and
bin 2 takes four. Each triplet counts the opening population in that
order. The last column counts new and old stars at the endpoint.

| End a | Dark bins | Stellar bins | Sink bin | Stars after births |
|---:|---|---|---:|---:|
| 0.0101 | 0, 3072, 1024 | 0, 0, 0 | absent | 1,646 |
| 0.010101 | 0, 3072, 1024 | 424, 1222, 0 | 1 | 1,660 |
| 0.010102 | 0, 3072, 1024 | 427, 1233, 0 | 1 | 1,672 |

The one-bin limit reproduced the ordinary step on each layout.
The initial joint and dark-only steps agreed, including the seed
at (32.031328, 13.281220, 7.031270) comoving Mpc/h. The near-tie
between sites on this lattice is documented in the [seed audit](../seed-gap/README.md).
The stars and sink began short steps in the second interval.
Existing stellar positions differed from ordinary drift by up to
1.42 × 10⁻¹⁴ comoving Mpc/h. The final sink lay 1.78 × 10⁻¹⁵
comoving Mpc/h from the dark-only orbit. These short intervals leave
changes at the scale of rounding. This motivated the longer direct
comparison above.

The sink accreted 1,287.006 M☉/h and delivered 57.83516 units of
10¹⁰ M☉/h × (km/s)² in heat. The largest relative discrepancy from
0.005 ΔM c² was below 2.46 × 10⁻¹⁶. Across the [nine cases](results.json)
the maximum relative drifts in baryon mass, enrichment-adjusted metal
mass and momentum components were below 2.25 × 10⁻¹⁴, 7.76 × 10⁻¹⁴
and 2.25 × 10⁻¹³. All gas cells kept positive mass and thermal energy.
A four-rank run deliberately selected different clock types across
ranks and then exhausted the bin cap. After both rejections its retry
matched the uninterrupted four-rank run.

## Restart through the public MPI driver

Use the [two-job commands](../../../docs/galaxy/COSMIC_MPI.md#run-and-resume-on-a-different-rank-count)
with `--particle-blocks 6e-14 8` on both jobs in a fresh directory.
This separate [driver fixture](driver/case.py) uses a symmetric lattice,
Ωₘ = 0.308, ε = 0.125 comoving Mpc/h and a very small stellar target.
Its clocks depend on this input. The first step was uniform. On the
second, eight dark particles and six stars used half steps, the black
hole used the outer step and 41,580 short half-kicks were scheduled.

[Two writers](driver/evidence/seed2.xz) saved the active seed and
4,096 stars. [Three readers](driver/evidence/resume3.xz) reached
a = 0.010101 with exactly the same per-ID material records, 8,192
stellar records, birth and sink histories and clock decisions as
[three uninterrupted ranks](driver/evidence/direct3.xz). The maximum
relative source difference was 2.50 × 10⁻¹⁴ or less. The complete files
differ in floating-point totals. A second reader selecting dark-only
steps at identical η and depth rejected the checkpoint without writing.
The independent [decoder](../source-driver-mpi/checkpoint.py) verified
182 pages in the three snapshots. [Driver results](driver/results.json)
include the physical hashes and source comparisons.

## Reproduce the reductions

From the repository root, with Python 3.10 or later, replay the archived
REANA measurements without launching an evolution.

```sh
d=benchmarks/cosmology/particle-blocks
python3 -B "$d/compare.py" | cmp - "$d/results.json"
python3 -B "$d/refinement.py" | cmp - "$d/refinement.json"
python3 -B "$d/driver/compare.py" | cmp - "$d/driver/results.json"
```

Each case ran in a separate workflow with one thread per library.
The [32 preflights](controls.json) cover 26 existing tests at
`51aaaad7a` and six checks at `556ae86e9`, including damaged returns,
empty gas owners, and 3 → 2 → 1 checkpoint ownership. The
[seven drift receipts](arcs.json) at `a504c1f37` include the repeated
six-body control. Each Rust job requested one CPU and 3 GiB.

The [active](case.py) and [driver](driver/evidence/receipts.json)
workflows used the MPI examples built from `c4876f9ef` with MPICH,
one CPU requested per rank and 8 GiB per job. The containers expose
one processor. Each workflow checked distinct process IDs. Two
preflight uploads and one driver upload resumed on the same REANA
handles before execution. The readers consumed the verified writer
archive. The receipts retain command, input and output digests and
runtime resource reports for all 52 jobs.
