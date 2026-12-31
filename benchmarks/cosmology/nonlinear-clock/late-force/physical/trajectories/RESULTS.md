# The effect of refining the force mesh falls by a factor of 8.66

For the same 262,144 dark matter particles, the second grid refinement
changed the final positions and peculiar velocities **8.66 times less**
than the first. Both shared clocks gave this result. The
[registered comparison](PROTOCOL.md) continued the matched
[`rust512-half` catalogue](../../../LATE.md) from a = 1 to 1.00030.

The 100 comoving Mpc/h box used direct short forces, TSC and a Gaussian
length of 1.171875 comoving Mpc/h. This fixed length spans 1.5, 3 and
6 cells. The cutoff remained 9.375 comoving Mpc/h and the comoving
spline softening ε remained 0.01 Mpc/h.

## What changes with the mesh?

Subtract the next finer endpoint by particle ID. The table gives vector
RMS changes using minimum-image displacements and v = q/a.

| Shared steps | PM grids | Position RMS (comoving Mpc/h) | Velocity RMS (km/s) |
| ---: | --- | ---: | ---: |
| 4 | 128³ − 256³ | 2.65754 × 10⁻¹⁰ | 1.77205 × 10⁻⁴ |
| 4 | 256³ − 512³ | 3.06820 × 10⁻¹¹ | 2.04585 × 10⁻⁵ |
| 8 | 128³ − 256³ | 2.65755 × 10⁻¹⁰ | 1.77206 × 10⁻⁴ |
| 8 | 256³ − 512³ | 3.06821 × 10⁻¹¹ | 2.04585 × 10⁻⁵ |

**Changing the clock alone moved particles more than either grid
refinement.** On each mesh, four versus eight steps changed positions
by 4.035 × 10⁻⁹ comoving Mpc/h RMS and velocities by 3.512 × 10⁻⁴ km/s
RMS. Much of that change is common to the meshes. To measure how well
the clocks agree about the mesh effect, subtract the two clocks' grid
differences as vectors. Divide the resulting RMS by the eight-step grid
difference RMS. For 128³ versus 256³ the fractions are 0.0236% for
position and 0.000174% for velocity. For 256³ versus 512³ they are
0.0882% and 0.000744%. The absolute position residuals between clocks
are only 6.27 × 10⁻¹⁴ and 2.71 × 10⁻¹⁴ comoving Mpc/h, where roundoff
can matter.

## Controls and clustering

All seven Rust preflights and six trajectory workflows completed on
REANA on 30 December 2026. All 15 [checks](results.json) passed.

- The six normalized canonical momentum drifts stayed below 4.87 × 10⁻¹⁹.
  All IDs and masses matched the input.
- The largest clock differences were 4.035 × 10⁻⁷ ε for position RMS
  and 6.684 × 10⁻⁷ for relative velocity RMS, below the existing limits
  of 0.00207873 ε and 0.0005504.
- All twelve [direct Fourier](../../../STRUCTURE.md) time comparisons
  passed. The largest absolute fractional power changes were
  7.74 × 10⁻¹² or less between clocks and 3.15 × 10⁻¹³ or less between
  meshes. Every coherence was unity to within 3 × 10⁻¹⁶.
- All six endpoints contained the same 216 periodic friends-of-friends
  groups with at least 64 members. The 48,867 particle IDs and all
  12,043,599 within-group pairs agreed.

This adds a short trajectory measurement to the [instantaneous
forces](../RESULTS.md). The ratio describes successive differences in
one late state. There is no independent trajectory reference or new PM
acceptance threshold. The power reader reports the existing time flags
for every band, but only comparisons between clocks enter the checks.
The [coarse shared-step miss](../../../LATE.md) and
[full-history halo-count failure](../../../softening/histories/RESULTS.md)
remain. Issue #66 still needs evidence over a matched expansion history.
This run used one process and shared time steps with no gas.

## Reproduction

The [receipts](receipts.json) identify the Linux x86-64 build from
`2661670d2`, CPU and memory requests, all seven independent controls,
exact solver commands, input hashes, clock epochs and packet hashes. The
release build used rustc 1.101.0, LTO disabled and 16 codegen units. All
evolutions and test harnesses ran on REANA. For the release executable use

```sh
CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 \
    cargo build --locked --release -p cosmology --example tsc-trajectory
```

Use the [registered preflight](PROTOCOL.md) with the matching release
test harnesses for `tsc-trajectory` and `cosmology-box`. In each fresh
trajectory job stage the executable as `solver`, [case.py](case.py)
and the exact late `initial.csv`. The latter is also present as
`initial.csv.part*` in each trajectory workflow. Joining these numbered
parts in order and decoding the XZ stream recovers the CSV. Set eight
Rayon workers, one OpenMP and BLAS thread, and run
`python3 -B case.py KEY` with the key in the receipts. The workflows
requested eight CPUs each. Their `nproc` readings were one under this
environment. These records cannot establish parallel speedup.

To recompute the comparisons, download `endpoint.csv.gz` from each
listed trajectory into `packets/KEY/`. Keep the old comparison definitions
and the matched protocol bundle in the repository. The archive reduction
used Python 3.12.13, NumPy 2.6.0 and SciPy 1.18.1. From this directory run

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
python3 -B measure.py initial.csv packets > replay.json
```

The [reader](measure.py) checks the transferred and decompressed endpoint
digests, ID and mass arrays, epochs and stored velocities against q/a.
It reuses the [direct modes and periodic groups](../../../late_review.py)
on the unrounded particle states. The full catalogues remain in their
REANA workspaces. The archived [results](results.json) contain the signed
changes, group overlap inventories, response ratios and control verdicts.
